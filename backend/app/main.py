from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from backend.app.api.routes.generate import router as generate_router
from backend.app.core.exceptions import ApplicationError


app = FastAPI(title="Diplomat AI", version="0.1.0")


@app.exception_handler(ApplicationError)
async def handle_application_error(
    request: Request, exc: ApplicationError
) -> JSONResponse:
    del request
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "detail": {
                "code": exc.code,
                "message": exc.public_message,
                **exc.public_details,
            }
        },
        headers=exc.response_headers,
    )


app.include_router(generate_router)
