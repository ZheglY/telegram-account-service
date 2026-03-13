from pydantic import BaseModel


class MessageRequest(BaseModel):
    message: str


class TelegramSessionInitRequest(BaseModel):
    session_name: str
    phone: str
    force_sms: bool = False


class TelegramSessionConfirmRequest(BaseModel):
    session_name: str
    phone: str
    code: str
    password: str | None = None


class ListenRequest(BaseModel):
    start: bool = True
    
