from datetime import datetime, timezone

from prisma import Prisma
from app.utils.database import db
from app.utils.Apierros import AppError


async def check_story_existance(story_id:int):
    now = datetime.now(timezone.utc)
    exists = await db.query_raw("""
                               
                               select id,user_id,content from story where id = $1 and expires_at >= $2::timestamptz and is_deleted = false
                               
                               """,story_id ,now )
    
    
    if len(exists) <= 0:
        raise AppError(message="Story Does not exist",status=404)
    
    return exists



async def insert_story_query(tx:Prisma,story_id:int,user_id:int):
    seen = await tx.query_raw("""
                                      
                                      insert into story_seen (story_id , user_id) values($1 ,$2) on conflict (story_id, user_id) do nothing
                                      
                                      """, story_id , user_id)