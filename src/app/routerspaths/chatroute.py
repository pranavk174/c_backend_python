from typing import List, Optional

from fastapi import APIRouter, Depends

from app.apis.chats import create_group, delete_message, edit_message, forward_messages, get_wallpaper, create_chat, get_chat_by_id,get_all_chats,get_all_members, get_emojis, reply_message, seen_message, send_message, set_wallpaper
from app.helpers.apiutils import check_multiple_message_existance
from app.middlewares.auth import is_chat_member, is_logged_in
from app.utils.Apierros import AppError
from app.utils.pydanticTypes.Chat.types import ChatApiResponse, DeleteType, Media, create_group_input
from app.utils.utils import is_image_url

chat_router = APIRouter(dependencies=[Depends(is_logged_in)])


@chat_router.get("/get-single-chat/{chat_id}", response_model=ChatApiResponse)
async def get_single_chat(
    chat_id: int, next_cursor: int | None = None, data=Depends(is_chat_member)
):
    return await get_chat_by_id(chat_id, next_cursor, data, limit=20)

@chat_router.get("/get-all-chats" , response_model=ChatApiResponse)
async def get_all_chatss(
    data= Depends(is_logged_in)
):
    return await get_all_chats(data)

@chat_router.post("/new-chat", response_model=ChatApiResponse)
async def create_new_chat(member_id: int, data=Depends(is_logged_in)):
    return await create_chat(member_id, data)

@chat_router.post("/reply-message", response_model=ChatApiResponse)
async def reply_message_api(message_id: int,content:str,media:Optional[List[int]]=[] ,data=Depends(is_logged_in)):
    return await reply_message(data,message_id,content,media)



@chat_router.get("/get_chat_members",response_model=ChatApiResponse)
async def get_chat_member(chat_id:int , data=Depends(is_logged_in), is_member=Depends(is_chat_member)):
    return await get_all_members(chat_id)

@chat_router.get("/get_emojis",response_model=ChatApiResponse)
async def get_all_emojis():
    return await get_emojis()

@chat_router.get("/get-wallpaper",response_model=ChatApiResponse)
async def get_wallpapers(data=Depends(is_logged_in)):
    return await get_wallpaper(data)
    

@chat_router.post("/create-group",response_model=ChatApiResponse)
async def create_new_group(input_props :create_group_input,data= Depends(is_logged_in)):
    return await create_group(data,input_props.member_ids,
        input_props.groupName,
        input_props.profile_pic)


@chat_router.post("/send-message",response_model=ChatApiResponse)
async def send_new_message(chat_ids:Optional[list[int]] = None,reciever_ids:Optional[list[int]] = None , media: Optional[list[Media]] = None ,content:Optional[str] = None, payload = Depends(is_logged_in)):
    return await send_message(payload,chat_ids,reciever_ids,content,media)
    
@chat_router.put("/edit-message",response_model=ChatApiResponse)
async def edit_message_api(message_id:int , content:str , data=Depends(is_logged_in)):
    return await edit_message(data,message_id,content)

@chat_router.delete("/delete-message",response_model=ChatApiResponse)
async def delete_message_api(message_ids:List[int],delete_type:DeleteType,data=Depends(is_logged_in)):
    return await delete_message(data,message_ids,delete_type=delete_type.upper())


#  under implentation stage , yet not completed very complex logic
@chat_router.post("/forward-message",response_model=ChatApiResponse)  
async def forward_message_api(message_ids:List[int],chat_ids: Optional[List[int]] = None,
    reciever_ids: Optional[List[int]] = None,payload=Depends(is_logged_in)):
    # print(chat_data , "chat_dataasddasasa")
    return await forward_messages(payload,message_ids,chat_ids,reciever_ids)


@chat_router.post("/seen_message", response_model=ChatApiResponse)
async def seen_message_api(message_ids:List[int], data = Depends(is_logged_in)):
    return await seen_message(data,message_ids)


@chat_router.post("/set_wallpaper", response_model=ChatApiResponse)
async def set_wallpaper_api(message_ids:List[int] ,image_url = Depends(is_image_url), data = Depends(is_logged_in)):
    if not image_url:
        raise AppError(message="Not a valid Image url")
    return await set_wallpaper(data,message_ids)