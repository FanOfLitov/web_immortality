from app.routers.auth import router as auth_router
from app.routers.users import router as users_router
from app.routers.capsules import router as capsules_router
from app.routers.messages import router as messages_router
from app.routers.polls import router as polls_router
from app.routers.posts import router as posts_router, wall_router
from app.routers.feed import router as feed_router

__all__ = [
    "auth_router",
    "users_router",
    "capsules_router",
    "messages_router",
    "polls_router",
    "posts_router",
    "wall_router",
    "feed_router",
]
