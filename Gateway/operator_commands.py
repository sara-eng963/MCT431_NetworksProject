"""Command format and MQTT topics shared by HTTP, the MQTT bridge, the broker and clients."""
from pydantic import BaseModel,ConfigDict,Field,StrictInt,StrictStr

class CommandRequest(BaseModel):
    model_config=ConfigDict(extra='forbid')
    action:StrictStr=Field(max_length=32)
    values:dict[str,StrictInt]=Field(default_factory=dict)
    cmd_id:StrictInt=Field(ge=1,le=0xffffffff)

class IdentifierRequest(BaseModel):
    model_config=ConfigDict(extra='forbid')
    nonce:StrictStr=Field(min_length=8,max_length=64)
