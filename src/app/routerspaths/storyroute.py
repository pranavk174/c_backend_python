from turtle import get_poly
from typing import List, Optional

from fastapi import APIRouter, Depends, Path, Query, Request, Response

from app.apis.story import create_story, delete_story, get_stories, like_story, reply_to_story, seen_story
from app.middlewares.auth import is_logged_in
from app.utils.pydanticTypes.Chat.types import Media
from app.utils.pydanticTypes.Story.types import CreateStoryInput, StoryApiResponse, StoryInput


story_router = APIRouter()


@story_router.post("/create-story",response_model=StoryApiResponse)
async def create_story_api(input:List[CreateStoryInput], data = Depends(is_logged_in)):
    return await create_story(data,input )



@story_router.get("/get-story",response_model=StoryApiResponse)
async def get_story_api(data = Depends(is_logged_in)):
    return await get_stories(data )



@story_router.post("/seen-story",response_model=StoryApiResponse)
async def seen_story_api(story_id:int,data = Depends(is_logged_in)):
    return await seen_story(data ,story_id)

@story_router.post("/like-story",response_model=StoryApiResponse)
async def seen_story_api(story_id:int,liked:bool,reaction_id:Optional[int]= None,data = Depends(is_logged_in)):
    return await like_story(data ,story_id,liked,reaction_id)


@story_router.post("/reply-story",response_model=StoryApiResponse)
async def reply_story_api(story_id:int,content:str,attachments:Optional[List[Media]]= [],data = Depends(is_logged_in)):
    return await reply_to_story(data ,story_id,content,attachments)


@story_router.post("/delete-story",response_model=StoryApiResponse)
async def delete_story_api(story_id:int,data = Depends(is_logged_in)):
    return await delete_story(data ,story_id)



