# runtime/scheduler.py
from datetime import timedelta
from temporalio.client import (
    Client,
    Schedule,
    ScheduleActionStartWorkflow,
    SchedulePolicy,
    ScheduleSpec,
    ScheduleState,
    ScheduleAlreadyRunningError,
    ScheduleOverlapPolicy,
    ScheduleUpdate,
    ScheduleUpdateInput,
)


from crawlers.base import CrawlerEntry

async def ensure_schedules(client: Client, crawler_configs: list[CrawlerEntry]):
    """
    Create the schedule of every crawler or update an existing one.
    On update only action, spec and policy are replaced; the state (e.g. paused via the UI) is kept.
    """
    for entry in crawler_configs:
        config = entry["config"]
        schedule_id = f"schedule-{config['name']}"

        action = ScheduleActionStartWorkflow(
            entry["workflow_class"].run,
            id=f"{config['name']}-scheduled-run",
            task_queue=config["task_queue"],
        )
        spec = ScheduleSpec(
            cron_expressions=config["cron_expressions"],
            time_zone_name="UTC",  # same as the old cron/scheduler.py, see docs/HARDENING.md
            jitter=timedelta(seconds=30),  # avoid thundering herd
        )
        # Skip a run if the previous one is still active instead of piling up
        policy = SchedulePolicy(overlap=ScheduleOverlapPolicy.SKIP)

        try:
            await client.create_schedule(
                schedule_id,
                schedule=Schedule(
                    action=action,
                    spec=spec,
                    policy=policy,
                    state=ScheduleState(note=f"Scheduled crawler: {config['name']}"),
                ),
            )
            print(f"Schedule created: {schedule_id}")
        except ScheduleAlreadyRunningError:
            async def update_schedule(input: ScheduleUpdateInput) -> ScheduleUpdate:
                schedule = input.description.schedule
                schedule.action = action
                schedule.spec = spec
                schedule.policy = policy
                return ScheduleUpdate(schedule=schedule)

            await client.get_schedule_handle(schedule_id).update(update_schedule)
            print(f"Schedule updated: {schedule_id}")
