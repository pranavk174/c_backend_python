from enum import Enum
from pydantic import BaseModel, Field
from typing import Annotated, Literal, Optional
from app.utils.Apiresponses import ApiResponse


class delete_type(str,Enum):
  onlyme = "onlyme"
  ONLYME ="ONLYME"
  OnlyMe = "OnlyMe"
  Everyone = "Everyone"
  everyone = "everyone"
  EVERYONE = "EVERYONE"
from pydantic import BaseModel
from typing import Optional, List, Union


class Chats(BaseModel):
    chat_id: int
    user_id: Optional[int] = None
    profile_pic: Optional[str] = None
    cover_pic: Optional[str] = None
    last_message: Optional[str] = None
    last_message_at: Optional[str] = None
    blocked: Optional[bool] = None
    isOnline: Optional[bool] = None
    name: str
    chat_type: str
    unread_count: int
    bio: Optional[str] = None
    email: Optional[str] = None
    mobile: Optional[str] = None


class Emoji(BaseModel):
    react_id: int
    emoji: str


class Emojis(BaseModel):
    items: List[Emoji]
    type: Literal["emojis"]


class Reaction(BaseModel):
    react_id: int
    user_id: int


class Chat(BaseModel):
    id: int
    sender_id: int
    created_at: str
    seen_at: Optional[str] = None
    is_forwarded: bool
    preview: Optional[str] = None
    content: Optional[str] = None
    seen_users: Optional[List[Optional[int]]] = None
    story_id: Optional[int] = None
    story_item: Optional[str] = None
    is_edited: bool
    reply_to_message_id: Optional[int] = None
    is_deleted: Optional[bool] = None
    reactions: List[Reaction]


class Message(BaseModel):
    id: int
    chat_id: int
    sender_id: int
    content: str
    created_at: str


class SingleChat(BaseModel):
    items: Optional[List[Chat]] = None
    has_more: bool 
    next_cursor: Optional[int] = None
    type: Literal["single_chat"]



class AllChats(BaseModel):
    type: Literal["all_chats"]
    items: Optional[List[Chats]] = None


class Wallpaper(BaseModel):
    url: Optional[ str ] = None
    type: Literal["wallpaper"]


class NewChat(BaseModel):
    chat_id: int
    type: Literal["new_chat"]


class Member(BaseModel):
    member_id: int
    role: str
    


class Members(BaseModel):
    type: Literal["members"]
    items: List[Member]


class create_group_input(BaseModel):
    groupName:str
    profile_pic: Optional[str] = None
    member_ids: List[int]
    





class FileType(str, Enum):
    IMAGE = "IMAGE"
    VIDEO = "VIDEO"
    AUDIO = "AUDIO"
    DOCUMENT = "DOCUMENT"


class DeleteType(str, Enum):
    # Apne GraphQL enum ke actual values yahan add karna
    FOR_ME = "FOR_ME"
    FOR_EVERYONE = "FOR_EVERYONE"
    



class Media(BaseModel):
    url: str
    file_name: str
    file_type: FileType
    file_size: str


class ChatInput(BaseModel):
    reciever_ids: Optional[list[int]] = None
    chat_ids: Optional[list[int]] = None
    message_ids: Optional[list[int]] = None
    delete_type: Optional[DeleteType] = None
    cursor: Optional[int] = None
    hasMore: Optional[bool] = None
    limit: Optional[int] = None
    content: Optional[str] = None
    reaction_id: Optional[int] = None
    media: Optional[list[Media]] = None


class NewGroupInput(BaseModel):
    groupName: str
    profile_pic: Optional[str] = None
    member_ids: list[int]
    cover_pic: Optional[str] = None
    
    
ChatResponse = Annotated[
    Union[
        SingleChat,
        AllChats,
        Emojis,
        Wallpaper,
        NewChat,
        Members,
    ],
    Field(discriminator="type")
]

class ChatApiResponse(ApiResponse):
    data: Optional[ChatResponse] = None
