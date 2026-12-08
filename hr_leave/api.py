import logging

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from .assistant import answer
from .auth import verified_employee
from .database import get_leave_balance
from .foundry import request_tool

app = FastAPI(title="HR Leave Assistant")
logger = logging.getLogger(__name__)


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question: str = Field(min_length=1, max_length=300)


@app.post("/v1/ask")
def ask(body: Question, object_id: str = Depends(verified_employee)):
    try:
        balance = get_leave_balance(object_id)
        if balance is None:
            raise HTTPException(status_code=404, detail="No leave balance is available")
        return {"answer": answer(body.question, balance, request_tool)}
    except HTTPException:
        raise
    except Exception:
        logger.exception("HR leave request failed")
        raise HTTPException(status_code=503, detail="Leave service is unavailable")
