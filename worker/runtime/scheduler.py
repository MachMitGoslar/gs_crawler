# runtime/scheduler.py
from datetime import timedelta

from temporalio.client import (
    Client,
    Schedule,
    ScheduleActionStartWorkflow,
    ScheduleAlreadyRunningError,
    ScheduleOverlapPolicy,
    SchedulePolicy,
    ScheduleSpec,
    ScheduleState,
    ScheduleUpdate,
    ScheduleUpdateInput,
)
from temporalio.service import RPCError, RPCStatusCode

from workflows.base import ScheduledRun
from runtime.registry import RegistryCrawler

RUN_TIMEOUT = timedelta(hours=1)

# Marks a pause that comes from `enabled: false`, so re-enabling only lifts that pause and not one set in the UI
REGISTRY_PAUSE_NOTE = "Pausiert: enabled: false in crawlers.yaml"


async def ensure_schedule(client: Client, crawler: RegistryCrawler, run: ScheduledRun) -> None:
    """
    Create the schedule of a crawler or update an existing one from crawlers.yaml.
    On update only action, spec and policy are replaced; a pause set in the UI is kept.
    A new, enabled schedule with run_on_start is triggered once, like the old containers on start.
    """
    action = ScheduleActionStartWorkflow(
        run["entry"]["workflow_class"].run,
        args=run["args"],
        id=f"{crawler.id}-scheduled-run",
        task_queue=crawler.task_queue,
        # A run that never ends (e.g. a workflow task failing over and over) turns red after this instead of
        # blocking every further run of the schedule (overlap SKIP)
        execution_timeout=RUN_TIMEOUT,
    )
    spec = ScheduleSpec(
        cron_expressions=crawler.cron_expressions,
        time_zone_name="UTC",  # same as the old cron/scheduler.py, see docs/HARDENING.md
        jitter=timedelta(seconds=30),  # avoid thundering herd
    )
    # Skip a run if the previous one is still active instead of piling up
    policy = SchedulePolicy(overlap=ScheduleOverlapPolicy.SKIP)

    try:
        await client.create_schedule(
            crawler.schedule_id,
            schedule=Schedule(
                action=action,
                spec=spec,
                policy=policy,
                state=ScheduleState(
                    paused=not crawler.enabled,
                    note=REGISTRY_PAUSE_NOTE if not crawler.enabled else f"Crawler {crawler.id}",
                ),
            ),
        )
        print(f"Schedule created: {crawler.schedule_id}" + ("" if crawler.enabled else " (paused)"))
        if crawler.enabled and run["run_on_start"]:
            await client.get_schedule_handle(crawler.schedule_id).trigger()
        return
    except ScheduleAlreadyRunningError:
        pass

    handle = client.get_schedule_handle(crawler.schedule_id)
    orphaned: list[str] = []

    async def update_schedule(input: ScheduleUpdateInput) -> ScheduleUpdate:
        schedule = input.description.schedule
        old = schedule.action
        # Crawler moved to another workflow type or queue: runs still open on the old queue have no worker
        # any more and, with overlap SKIP, would block every further run of this schedule
        if isinstance(old, ScheduleActionStartWorkflow) and (old.workflow, old.task_queue) != (action.workflow, action.task_queue):
            orphaned.extend(r.workflow_id for r in input.description.info.running_actions)
        schedule.action = action
        schedule.spec = spec
        schedule.policy = policy
        return ScheduleUpdate(schedule=schedule)

    await handle.update(update_schedule)

    for workflow_id in orphaned:
        try:
            await client.get_workflow_handle(workflow_id).terminate(reason=f"{crawler.id} läuft jetzt auf {crawler.task_queue}")
            print(f"Terminated orphaned run: {workflow_id}")
        except RPCError as e:
            if e.status != RPCStatusCode.NOT_FOUND:
                raise

    state = (await handle.describe()).schedule.state
    if not crawler.enabled and not state.paused:
        await handle.pause(note=REGISTRY_PAUSE_NOTE)
        print(f"Schedule paused: {crawler.schedule_id}")
    elif crawler.enabled and state.paused and state.note == REGISTRY_PAUSE_NOTE:
        await handle.unpause(note=f"Crawler {crawler.id}")
        print(f"Schedule resumed: {crawler.schedule_id}")
    else:
        print(f"Schedule updated: {crawler.schedule_id}")


async def remove_stale_schedules(client: Client, registry: list[RegistryCrawler]) -> None:
    """
    Delete crawler schedules (schedule-*) whose crawler is not on Temporal anymore,
    e.g. switched back to a container or removed from crawlers.yaml. Every worker runs this;
    it is idempotent, a schedule already deleted by another worker is ignored.
    """
    wanted = {c.schedule_id for c in registry if c.temporal}
    async for listed in await client.list_schedules():
        if not listed.id.startswith("schedule-") or listed.id in wanted:
            continue
        try:
            await client.get_schedule_handle(listed.id).delete()
            print(f"Schedule deleted: {listed.id}")
        except RPCError as e:
            if e.status != RPCStatusCode.NOT_FOUND:
                raise


async def ensure_health_schedule(client: Client, workflow_class: type, schedule_id: str, task_queue: str, cron: str) -> None:
    """Schedule of the output freshness check; a pause set in the UI is kept like for crawlers."""
    action = ScheduleActionStartWorkflow(workflow_class.run, id=f"{schedule_id}-run", task_queue=task_queue)
    spec = ScheduleSpec(cron_expressions=[cron], time_zone_name="UTC")
    policy = SchedulePolicy(overlap=ScheduleOverlapPolicy.SKIP)
    try:
        await client.create_schedule(schedule_id, Schedule(action=action, spec=spec, policy=policy))
        print(f"Schedule created: {schedule_id}")
    except ScheduleAlreadyRunningError:
        async def update_schedule(input: ScheduleUpdateInput) -> ScheduleUpdate:
            schedule = input.description.schedule
            schedule.action, schedule.spec, schedule.policy = action, spec, policy
            return ScheduleUpdate(schedule=schedule)

        await client.get_schedule_handle(schedule_id).update(update_schedule)
        print(f"Schedule updated: {schedule_id}")
