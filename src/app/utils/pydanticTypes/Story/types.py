from pydantic import BaseModel
from typing import List, Optional
from enum import Enum

from app.utils.Apiresponses import ApiResponse


class StoryInput(BaseModel):
    text_data: Optional[str] = None
    content: Optional[str] = None
    message_id: Optional[int] = None

class CreateStoryInput(StoryInput):
     pass

class StoryLikeInput(BaseModel):
    id: int
    like: bool
    reaction_id: Optional[int] = None


class ForwardType(str, Enum):
    private = "private"
    group = "group"


class ForwardTargetInput(BaseModel):
    type: ForwardType
    recipientId: Optional[int] = None
    chatId: Optional[int] = None


class ForwardStoryInput(BaseModel):
    storyId: int
    message: Optional[str] = None
    targets: list[ForwardTargetInput]
    
    
class Story(BaseModel):
    id: int
    user_id: int
    text_data: Optional[str] = None
    content: Optional[str] = None
    created_at: str
    name: str
    profile_pic: Optional[str] = None
    likes_count: int
    expires_at: str


class StoryInteractions(BaseModel):
    id: int
    name: str
    seen: bool
    liked: bool
    seen_at: str
    liked_at: Optional[str] = None
    profile_pic: Optional[str] = None


class StoryContent(BaseModel):
    id: int
    text_data: str
    content: str
    created_at: str
    seen: Optional[bool] = None
    liked: Optional[bool] = None
    interactions: Optional[list[StoryInteractions]] = None


class UserStories(BaseModel):
    user_id: int
    name: str
    profile_pic: Optional[str] = None
    stories: Optional[list[StoryContent]] = None
    
    

class StoriesData(BaseModel):
    stories: list[UserStories]


class StoryData(BaseModel):
    story: UserStories


class StoryApiResponse(ApiResponse): 
    data: Optional[StoriesData | StoryData] = None
   