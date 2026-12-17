"""HTTP responses of the download endpoints; only routers import this module."""

from collections.abc import Iterator
from typing import Any

from fastapi.responses import StreamingResponse

from src.shared.export import ExportFormat


def download_responses(description: str) -> dict[int | str, dict[str, Any]]:
    """Return the OpenAPI ``responses`` of an endpoint that sends a file in either format."""
    return {
        200: {
            "description": description,
            "content": {
                ExportFormat.CSV.media_type: {"schema": {"type": "string"}},
                ExportFormat.XLSX.media_type: {"schema": {"type": "string", "format": "binary"}},
            },
        }
    }


def file_response(
    filename: str, content: Iterator[bytes], export_format: ExportFormat
) -> StreamingResponse:
    """Return a response that sends the content as a file to save under filename."""
    return StreamingResponse(
        content,
        media_type=export_format.media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
