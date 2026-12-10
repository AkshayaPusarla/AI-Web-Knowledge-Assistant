from fastapi import APIRouter, Depends, HTTPException, status
from groq import APIConnectionError, APIStatusError, APITimeoutError
from sqlalchemy.orm import Session

from app.database.database import get_db
from app.schemas.chat_schema import WebsiteChatRequest, WebsiteChatResponse
from app.services.chat_service import chat_with_website


router = APIRouter(tags=["AI Assistant"])


@router.post(
    "/websites/{website_id}/chat",
    response_model=WebsiteChatResponse,
)
def chat_with_website_endpoint(
    website_id: int,
    request: WebsiteChatRequest,
    db: Session = Depends(get_db),
):
    try:
        return chat_with_website(
            db=db,
            website_id=website_id,
            question=request.message,
            history=[item.model_dump() for item in request.history],
        )
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(error),
        )
    except RuntimeError as error:
        message = str(error)
        response_status = (
            status.HTTP_503_SERVICE_UNAVAILABLE
            if "GROQ_API_KEY" in message
            else status.HTTP_502_BAD_GATEWAY
        )
        raise HTTPException(status_code=response_status, detail=message)
    except APITimeoutError:
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail="The AI provider timed out. Please try again.",
        )
    except APIConnectionError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not connect to the AI provider. Please try again.",
        )
    except APIStatusError as error:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"The AI provider returned an error (HTTP {error.status_code}).",
        )
