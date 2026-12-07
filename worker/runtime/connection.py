# runtime/connection.py
"""The one place that connects to Temporal: address, namespace and data converter are the same everywhere."""
import os

from temporalio.client import Client
from temporalio.contrib.pydantic import pydantic_data_converter


def temporal_address() -> str:
    """TEMPORAL_HOST may already contain the port; otherwise TEMPORAL_PORT is added."""
    host = os.getenv("TEMPORAL_HOST", "localhost")
    return host if ":" in host else f"{host}:{os.getenv('TEMPORAL_PORT', '7233')}"


async def connect() -> Client:
    return await Client.connect(
        temporal_address(),
        namespace=os.getenv("TEMPORAL_NAMESPACE", "default"),
        data_converter=pydantic_data_converter,
    )
