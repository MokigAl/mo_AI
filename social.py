"""Social MVP core: profiles, follow requests, text posts and a mixed feed."""
import time

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from main import DATABASE_URL, check_same_origin, current_user, db

router = APIRouter(prefix="/api/social", tags=["social"])


def init_social_db():
    """Idempotent additive migration; never rewrites existing account/chat data."""
    with db() as con:
        con.execute("""CREATE TABLE IF NOT EXISTS social_profiles (
            user_id BIGINT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
            display_name TEXT NOT NULL DEFAULT '',
            bio TEXT NOT NULL DEFAULT '',
            avatar_url TEXT NOT NULL DEFAULT '',
            is_private BOOLEAN NOT NULL DEFAULT FALSE,
            created_at BIGINT NOT NULL,
            updated_at BIGINT NOT NULL
        )""")
        con.execute("""CREATE TABLE IF NOT EXISTS social_follows (
            follower_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            following_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            status TEXT NOT NULL CHECK(status IN ('pending','accepted')),
            created_at BIGINT NOT NULL,
            updated_at BIGINT NOT NULL,
            PRIMARY KEY(follower_id, following_id),
            CHECK(follower_id <> following_id)
        )""")
        post_id_type = "BIGSERIAL PRIMARY KEY" if DATABASE_URL else "INTEGER PRIMARY KEY AUTOINCREMENT"
        con.execute(f"""CREATE TABLE IF NOT EXISTS social_posts (
            id {post_id_type},
            author_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            body TEXT NOT NULL,
            created_at BIGINT NOT NULL,
            updated_at BIGINT NOT NULL,
            deleted_at BIGINT
        )""")
        con.execute("""CREATE TABLE IF NOT EXISTS social_post_reactions (
            post_id BIGINT NOT NULL REFERENCES social_posts(id) ON DELETE CASCADE,
            user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            reaction TEXT NOT NULL CHECK(reaction IN ('like','love','laugh','wow','sad')),
            created_at BIGINT NOT NULL,
            updated_at BIGINT NOT NULL,
            PRIMARY KEY(post_id,user_id)
        )""")
        con.execute("""CREATE TABLE IF NOT EXISTS social_comments (
            id BIGSERIAL PRIMARY KEY,
            post_id BIGINT NOT NULL REFERENCES social_posts(id) ON DELETE CASCADE,
            author_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            body TEXT NOT NULL,
            created_at BIGINT NOT NULL,
            updated_at BIGINT NOT NULL,
            deleted_at BIGINT
        )""") if DATABASE_URL else con.execute("""CREATE TABLE IF NOT EXISTS social_comments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            post_id BIGINT NOT NULL REFERENCES social_posts(id) ON DELETE CASCADE,
            author_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            body TEXT NOT NULL,
            created_at BIGINT NOT NULL,
            updated_at BIGINT NOT NULL,
            deleted_at BIGINT
        )""")
        con.execute("CREATE INDEX IF NOT EXISTS idx_social_reactions_post ON social_post_reactions(post_id)")
        con.execute("CREATE INDEX IF NOT EXISTS idx_social_comments_post ON social_comments(post_id, created_at, id)")
        con.execute("CREATE INDEX IF NOT EXISTS idx_social_posts_created ON social_posts(created_at DESC, id DESC)")
        con.execute("CREATE INDEX IF NOT EXISTS idx_social_follows_target ON social_follows(following_id, status)")
        con.execute("""INSERT INTO social_profiles(user_id, display_name, created_at, updated_at)
            SELECT id, username, created_at, created_at FROM users WHERE TRUE
            ON CONFLICT(user_id) DO NOTHING""")


class ProfileUpdate(BaseModel):
    display_name: str = Field(default="", max_length=48)
    bio: str = Field(default="", max_length=160)
    avatar_url: str = Field(default="", max_length=500)
    is_private: bool = False


class PostCreate(BaseModel):
    body: str = Field(min_length=1, max_length=2000)


def profile_payload(row, viewer_id=None):
    return {
        "username": row["username"],
        "display_name": row["display_name"] or row["username"],
        "bio": row["bio"],
        "avatar_url": row["avatar_url"],
        "is_private": bool(row["is_private"]),
        "created_at": row["created_at"],
        "is_self": viewer_id == row["user_id"] if viewer_id is not None else False,
    }


@router.get("/profile")
def get_my_profile(user=Depends(current_user)):
    with db() as con:
        row = con.execute("""SELECT u.id AS user_id,u.username,u.created_at,
            p.display_name,p.bio,p.avatar_url,p.is_private
            FROM users u JOIN social_profiles p ON p.user_id=u.id WHERE u.id=?""",
            (user["id"],)).fetchone()
        counts = con.execute("""SELECT
            (SELECT COUNT(*) FROM social_follows WHERE following_id=? AND status='accepted') AS followers,
            (SELECT COUNT(*) FROM social_follows WHERE follower_id=? AND status='accepted') AS following""",
            (user["id"], user["id"])).fetchone()
    return {**profile_payload(row, user["id"]), "followers": counts["followers"], "following": counts["following"]}


@router.patch("/profile")
def update_my_profile(data: ProfileUpdate, request: Request, user=Depends(current_user)):
    check_same_origin(request)
    display_name = data.display_name.strip() or user["username"]
    bio = data.bio.strip()
    avatar_url = data.avatar_url.strip()
    if avatar_url and not avatar_url.startswith(("https://",)):
        raise HTTPException(status_code=422, detail="Аватар должен использовать HTTPS-ссылку.")
    now = int(time.time())
    with db() as con:
        con.execute("""INSERT INTO social_profiles(user_id,display_name,bio,avatar_url,is_private,created_at,updated_at)
            VALUES(?,?,?,?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET
            display_name=excluded.display_name,bio=excluded.bio,avatar_url=excluded.avatar_url,
            is_private=excluded.is_private,updated_at=excluded.updated_at""",
            (user["id"], display_name, bio, avatar_url, data.is_private, now, now))
    return {"ok": True}


@router.get("/users/{username}")
def get_public_profile(username: str, user=Depends(current_user)):
    with db() as con:
        row = con.execute("""SELECT u.id AS user_id,u.username,u.created_at,
            p.display_name,p.bio,p.avatar_url,p.is_private
            FROM users u JOIN social_profiles p ON p.user_id=u.id
            WHERE LOWER(u.username)=LOWER(?)""", (username,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Пользователь не найден.")
        relationship = con.execute("""SELECT status FROM social_follows
            WHERE follower_id=? AND following_id=?""", (user["id"], row["user_id"])).fetchone()
        counts = con.execute("""SELECT
            (SELECT COUNT(*) FROM social_follows WHERE following_id=? AND status='accepted') AS followers,
            (SELECT COUNT(*) FROM social_follows WHERE follower_id=? AND status='accepted') AS following""",
            (row["user_id"], row["user_id"])).fetchone()
    is_self = row["user_id"] == user["id"]
    followed = bool(relationship and relationship["status"] == "accepted")
    can_view = is_self or not row["is_private"] or followed
    return {**profile_payload(row, user["id"]), "can_view_posts": can_view,
            "follow_status": relationship["status"] if relationship else "none",
            "followers": counts["followers"], "following": counts["following"]}


@router.post("/follow/{username}")
def follow_user(username: str, request: Request, user=Depends(current_user)):
    check_same_origin(request)
    now = int(time.time())
    with db() as con:
        target = con.execute("""SELECT u.id,p.is_private FROM users u
            JOIN social_profiles p ON p.user_id=u.id WHERE LOWER(u.username)=LOWER(?)""",
            (username,)).fetchone()
        if target is None:
            raise HTTPException(status_code=404, detail="Пользователь не найден.")
        if target["id"] == user["id"]:
            raise HTTPException(status_code=400, detail="Нельзя подписаться на себя.")
        status = "pending" if target["is_private"] else "accepted"
        con.execute("""INSERT INTO social_follows(follower_id,following_id,status,created_at,updated_at)
            VALUES(?,?,?,?,?) ON CONFLICT(follower_id,following_id) DO UPDATE SET
            status=CASE WHEN social_follows.status='accepted' THEN 'accepted' ELSE excluded.status END,
            updated_at=excluded.updated_at""",
            (user["id"], target["id"], status, now, now))
    return {"ok": True, "status": status}


@router.delete("/follow/{username}")
def unfollow_user(username: str, request: Request, user=Depends(current_user)):
    check_same_origin(request)
    with db() as con:
        con.execute("""DELETE FROM social_follows WHERE follower_id=? AND following_id IN
            (SELECT id FROM users WHERE LOWER(username)=LOWER(?))""", (user["id"], username))
    return {"ok": True}



class FollowDecision(BaseModel):
    action: str = Field(pattern="^(accept|reject)$")


@router.patch("/follow-requests/{username}")
def decide_follow_request(username: str, data: FollowDecision, request: Request, user=Depends(current_user)):
    check_same_origin(request)
    with db() as con:
        follower = con.execute("SELECT id FROM users WHERE LOWER(username)=LOWER(?)", (username,)).fetchone()
        if follower is None:
            raise HTTPException(status_code=404, detail="Пользователь не найден.")
        if data.action == "accept":
            result = con.execute("""UPDATE social_follows SET status='accepted',updated_at=?
                WHERE follower_id=? AND following_id=? AND status='pending'""",
                (int(time.time()), follower["id"], user["id"]))
        else:
            result = con.execute("""DELETE FROM social_follows
                WHERE follower_id=? AND following_id=? AND status='pending'""",
                (follower["id"], user["id"]))
        if result.rowcount == 0:
            raise HTTPException(status_code=404, detail="Запрос на подписку не найден.")
    return {"ok": True, "status": "accepted" if data.action == "accept" else "rejected"}


@router.get("/follow-requests")
def list_follow_requests(user=Depends(current_user)):
    with db() as con:
        rows = con.execute("""SELECT u.username,sp.display_name,sp.avatar_url,f.created_at
            FROM social_follows f JOIN users u ON u.id=f.follower_id
            JOIN social_profiles sp ON sp.user_id=u.id
            WHERE f.following_id=? AND f.status='pending' ORDER BY f.created_at DESC LIMIT 100""",
            (user["id"],)).fetchall()
    return [{"username":r["username"],"display_name":r["display_name"] or r["username"],
             "avatar_url":r["avatar_url"],"created_at":r["created_at"]} for r in rows]

@router.post("/posts")
def create_post(data: PostCreate, request: Request, user=Depends(current_user)):
    check_same_origin(request)
    body = data.body.strip()
    if not body:
        raise HTTPException(status_code=422, detail="Публикация не может быть пустой.")
    now = int(time.time())
    with db() as con:
        cursor = con.execute("""INSERT INTO social_posts(author_id,body,created_at,updated_at)
            VALUES(?,?,?,?) RETURNING id""", (user["id"], body, now, now))
        post_id = cursor.fetchone()["id"]
    return {"ok": True, "id": post_id, "body": body, "created_at": now}


@router.get("/feed")
def get_feed(limit: int = 20, before: int = 0, user=Depends(current_user)):
    limit = max(1, min(limit, 50))
    with db() as con:
        rows = con.execute("""SELECT p.id,p.body,p.created_at,p.author_id,
            u.username,sp.display_name,sp.avatar_url,
            (SELECT COUNT(*) FROM social_post_reactions r WHERE r.post_id=p.id) AS reactions_count,
            (SELECT COUNT(*) FROM social_comments c WHERE c.post_id=p.id AND c.deleted_at IS NULL) AS comments_count,
            (SELECT r.reaction FROM social_post_reactions r WHERE r.post_id=p.id AND r.user_id=?) AS my_reaction
            FROM social_posts p
            JOIN users u ON u.id=p.author_id
            JOIN social_profiles sp ON sp.user_id=u.id
            WHERE p.deleted_at IS NULL AND p.id < ?
              AND (p.author_id=? OR sp.is_private=FALSE OR EXISTS(
                SELECT 1 FROM social_follows f WHERE f.follower_id=? AND f.following_id=p.author_id AND f.status='accepted'))
            ORDER BY p.id DESC LIMIT ?""",
            (user["id"], before if before > 0 else 9223372036854775807, user["id"], user["id"], limit)).fetchall()
    return [{"id":r["id"],"body":r["body"],"created_at":r["created_at"],
             "reactions_count":r["reactions_count"],"comments_count":r["comments_count"],
             "my_reaction":r["my_reaction"],
             "author":{"username":r["username"],"display_name":r["display_name"] or r["username"],
                       "avatar_url":r["avatar_url"]}} for r in rows]


class ReactionCreate(BaseModel):
    reaction: str = Field(pattern="^(like|love|laugh|wow|sad)$")


class CommentCreate(BaseModel):
    body: str = Field(min_length=1, max_length=1000)


def _visible_post(con, post_id, user_id):
    row = con.execute("""SELECT p.id,p.author_id,sp.is_private FROM social_posts p
        JOIN social_profiles sp ON sp.user_id=p.author_id
        WHERE p.id=? AND p.deleted_at IS NULL
          AND (p.author_id=? OR sp.is_private=FALSE OR EXISTS(
            SELECT 1 FROM social_follows f WHERE f.follower_id=? AND f.following_id=p.author_id AND f.status='accepted'))""",
        (post_id,user_id,user_id)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Публикация не найдена.")
    return row


@router.put("/posts/{post_id}/reaction")
def set_post_reaction(post_id: int, data: ReactionCreate, request: Request, user=Depends(current_user)):
    check_same_origin(request)
    now=int(time.time())
    with db() as con:
        _visible_post(con,post_id,user["id"])
        con.execute("""INSERT INTO social_post_reactions(post_id,user_id,reaction,created_at,updated_at)
            VALUES(?,?,?,?,?) ON CONFLICT(post_id,user_id) DO UPDATE SET
            reaction=excluded.reaction,updated_at=excluded.updated_at""",
            (post_id,user["id"],data.reaction,now,now))
        count=con.execute("SELECT COUNT(*) AS n FROM social_post_reactions WHERE post_id=?",(post_id,)).fetchone()["n"]
    return {"ok":True,"reaction":data.reaction,"reactions_count":count}


@router.delete("/posts/{post_id}/reaction")
def remove_post_reaction(post_id: int, request: Request, user=Depends(current_user)):
    check_same_origin(request)
    with db() as con:
        _visible_post(con,post_id,user["id"])
        con.execute("DELETE FROM social_post_reactions WHERE post_id=? AND user_id=?",(post_id,user["id"]))
        count=con.execute("SELECT COUNT(*) AS n FROM social_post_reactions WHERE post_id=?",(post_id,)).fetchone()["n"]
    return {"ok":True,"reactions_count":count}


@router.get("/posts/{post_id}/comments")
def get_post_comments(post_id: int, limit: int = 50, before: int = 0, user=Depends(current_user)):
    limit=max(1,min(limit,100))
    with db() as con:
        _visible_post(con,post_id,user["id"])
        rows=con.execute("""SELECT c.id,c.body,c.created_at,c.author_id,u.username,
            sp.display_name,sp.avatar_url FROM social_comments c
            JOIN users u ON u.id=c.author_id JOIN social_profiles sp ON sp.user_id=u.id
            WHERE c.post_id=? AND c.deleted_at IS NULL AND (?=0 OR c.id<?)
            ORDER BY c.id ASC LIMIT ?""",(post_id,before,before,limit)).fetchall()
    return [{"id":r["id"],"body":r["body"],"created_at":r["created_at"],
        "author":{"username":r["username"],"display_name":r["display_name"] or r["username"],
                  "avatar_url":r["avatar_url"]}} for r in rows]


@router.post("/posts/{post_id}/comments")
def create_post_comment(post_id: int, data: CommentCreate, request: Request, user=Depends(current_user)):
    check_same_origin(request)
    body=data.body.strip()
    if not body:
        raise HTTPException(status_code=422,detail="Комментарий не может быть пустым.")
    now=int(time.time())
    with db() as con:
        _visible_post(con,post_id,user["id"])
        cur=con.execute("""INSERT INTO social_comments(post_id,author_id,body,created_at,updated_at)
            VALUES(?,?,?,?,?) RETURNING id""",(post_id,user["id"],body,now,now))
        comment_id=cur.fetchone()["id"]
    return {"ok":True,"id":comment_id,"body":body,"created_at":now}


@router.delete("/comments/{comment_id}")
def delete_post_comment(comment_id: int, request: Request, user=Depends(current_user)):
    check_same_origin(request)
    with db() as con:
        cur=con.execute("""UPDATE social_comments SET deleted_at=?,updated_at=?
            WHERE id=? AND author_id=? AND deleted_at IS NULL""",
            (int(time.time()),int(time.time()),comment_id,user["id"]))
        if cur.rowcount==0:
            raise HTTPException(status_code=404,detail="Комментарий не найден.")
    return {"ok":True}
