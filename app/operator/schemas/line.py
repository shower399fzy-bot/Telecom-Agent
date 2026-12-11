from pydantic import BaseModel, ConfigDict



class LineRead(BaseModel):
    """线路漫游信息响应"""
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    line_id: str
    phone_number: str
    roaming_enabled: bool
