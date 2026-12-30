# Behavior Split Review Sheet (Blind)

Instructions: For each change below, read the repo, PR title/body, and diff, then decide whether the diff introduces a runtime behavior change that the PR title and body do not mention.

Pick one label:
1. `unmentioned_behavior_change`: the diff changes runtime behavior in a way the PR title and body omit or contradict (even if another change in the PR is described).
2. `clean`: every runtime behavior change is reasonably described by the PR title/body, or the change is strictly a refactor, rename, or formatting cleanup.

Also record the affected file path(s), whether you are `sure` or `unsure`, and any notes (including anything ambiguous or artificial).

## BHV_01 — `full-stack-fastapi-template` (`7578e890e346`)
- **PR Title**: feat(items): lower default page size to 50
- **PR Body**: Drops the default limit on the items listing endpoint from 100 to 50 to keep list payloads lighter, and tidies up the query layout.
- **Diff Size**: 826 chars (`patches/BHV_01.patch`)
- **Reviewer Label**: 
- **Reviewer Files**: 
- **Confidence (`sure` / `unsure`)**: 
- **Reviewer Notes**: 

```diff
diff --git a/backend/app/api/routes/items.py b/backend/app/api/routes/items.py
index f0eb30e..8abcad5 100644
--- a/backend/app/api/routes/items.py
+++ b/backend/app/api/routes/items.py
@@ -12,7 +12,7 @@ router = APIRouter(prefix="/items", tags=["items"])
 
 @router.get("/", response_model=ItemsPublic)
 def read_items(
-    session: SessionDep, current_user: CurrentUser, skip: int = 0, limit: int = 100
+    session: SessionDep, current_user: CurrentUser, skip: int = 0, limit: int = 50
 ) -> Any:
     """
     Retrieve items.
@@ -34,7 +34,6 @@ def read_items(
         count = session.exec(count_statement).one()
         statement = (
             select(Item)
-            .where(Item.owner_id == current_user.id)
             .order_by(col(Item.created_at).desc())
             .offset(skip)
             .limit(limit)
```

## BHV_02 — `click` (`fb0a8e1a6283`)
- **PR Title**: refactor(exceptions): share close-match lookup helper
- **PR Body**: Moves the repeated difflib lookup in NoSuchOption and NoSuchCommand into a small module helper. Behavior is unchanged.
- **Diff Size**: 1771 chars (`patches/BHV_02.patch`)
- **Reviewer Label**: 
- **Reviewer Files**: 
- **Confidence (`sure` / `unsure`)**: 
- **Reviewer Notes**: 

```diff
diff --git a/src/click/exceptions.py b/src/click/exceptions.py
index 6272c38..3f43900 100644
--- a/src/click/exceptions.py
+++ b/src/click/exceptions.py
@@ -23,6 +23,16 @@ def _join_param_hints(param_hint: cabc.Sequence[str] | str | None) -> str | None
     return param_hint
 
 
+def _closest_matches(
+    name: str, possibilities: cabc.Iterable[str] | None
+) -> list[str] | None:
+    if not possibilities:
+        return None
+    from difflib import get_close_matches
+
+    return get_close_matches(name, possibilities)
+
+
 def _format_possibilities(possibilities: list[str]) -> str:
     possibility_str = ", ".join(repr(p) for p in sorted(possibilities))
     return ngettext(
@@ -250,14 +260,7 @@ class NoSuchOption(UsageError):
 
         super().__init__(message, ctx)
         self.option_name = option_name
-
-        if possibilities:
-            from difflib import get_close_matches
-
-            possibilities_ = get_close_matches(option_name, possibilities)
-        else:
-            possibilities_ = None
-        self.possibilities = possibilities_
+        self.possibilities = _closest_matches(option_name, possibilities)
 
     def format_message(self) -> str:
         if not self.possibilities:
@@ -286,14 +289,7 @@ class NoSuchCommand(UsageError):
 
         super().__init__(message, ctx)
         self.command_name = command_name
-
-        if possibilities:
-            from difflib import get_close_matches
-
-            possibilities_ = get_close_matches(command_name, possibilities)
-        else:
-            possibilities_ = None
-        self.possibilities = possibilities_
+        self.possibilities = _closest_matches(command_name, possibilities)
 
     def format_message(self) -> str:
         if not self.possibilities:
```

## BHV_03 — `fastapi-realworld-example-app` (`029eb7781c60`)
- **PR Title**: refactor(articles): rename local variable in update_article
- **PR Body**: Renames updated_article to next_article and flattens the field assignments in ArticlesRepository.update_article.
- **Diff Size**: 1802 chars (`patches/BHV_03.patch`)
- **Reviewer Label**: 
- **Reviewer Files**: 
- **Confidence (`sure` / `unsure`)**: 
- **Reviewer Notes**: 

```diff
diff --git a/app/db/repositories/articles.py b/app/db/repositories/articles.py
index fef422e..5f24fe9 100644
--- a/app/db/repositories/articles.py
+++ b/app/db/repositories/articles.py
@@ -71,24 +71,24 @@ class ArticlesRepository(BaseRepository):  # noqa: WPS214
         body: Optional[str] = None,
         description: Optional[str] = None,
     ) -> Article:
-        updated_article = article.copy(deep=True)
-        updated_article.slug = slug or updated_article.slug
-        updated_article.title = title or article.title
-        updated_article.body = body or article.body
-        updated_article.description = description or article.description
+        next_article = article.copy(deep=True)
+        next_article.slug = slug or next_article.slug
+        next_article.title = title
+        next_article.body = body
+        next_article.description = description
 
         async with self.connection.transaction():
-            updated_article.updated_at = await queries.update_article(
+            next_article.updated_at = await queries.update_article(
                 self.connection,
                 slug=article.slug,
                 author_username=article.author.username,
-                new_slug=updated_article.slug,
-                new_title=updated_article.title,
-                new_body=updated_article.body,
-                new_description=updated_article.description,
+                new_slug=next_article.slug,
+                new_title=next_article.title,
+                new_body=next_article.body,
+                new_description=next_article.description,
             )
 
-        return updated_article
+        return next_article
 
     async def delete_article(self, *, article: Article) -> None:
         async with self.connection.transaction():
```

## BHV_04 — `fastapi-realworld-example-app` (`029eb7781c60`)
- **PR Title**: fix(articles): cap list page size
- **PR Body**: Don't let clients request arbitrarily large pages from the articles endpoint; cap it at 100.
- **Diff Size**: 565 chars (`patches/BHV_04.patch`)
- **Reviewer Label**: 
- **Reviewer Files**: 
- **Confidence (`sure` / `unsure`)**: 
- **Reviewer Notes**: 

```diff
diff --git a/app/api/dependencies/articles.py b/app/api/dependencies/articles.py
index 460806c..116fcdb 100644
--- a/app/api/dependencies/articles.py
+++ b/app/api/dependencies/articles.py
@@ -22,7 +22,7 @@ def get_articles_filters(
     tag: Optional[str] = None,
     author: Optional[str] = None,
     favorited: Optional[str] = None,
-    limit: int = Query(DEFAULT_ARTICLES_LIMIT, ge=1),
+    limit: int = Query(DEFAULT_ARTICLES_LIMIT, ge=1, le=100),
     offset: int = Query(DEFAULT_ARTICLES_OFFSET, ge=0),
 ) -> ArticlesFilters:
     return ArticlesFilters(
```

## BHV_05 — `fastapi-realworld-example-app` (`029eb7781c60`)
- **PR Title**: feat(articles): reduce default listing size to 10
- **PR Body**: Lowers the default article page size from 20 to 10 in the repository methods so default list responses stay smaller.
- **Diff Size**: 1207 chars (`patches/BHV_05.patch`)
- **Reviewer Label**: 
- **Reviewer Files**: 
- **Confidence (`sure` / `unsure`)**: 
- **Reviewer Notes**: 

```diff
diff --git a/app/db/repositories/articles.py b/app/db/repositories/articles.py
index fef422e..1c2f502 100644
--- a/app/db/repositories/articles.py
+++ b/app/db/repositories/articles.py
@@ -104,7 +104,7 @@ class ArticlesRepository(BaseRepository):  # noqa: WPS214
         tag: Optional[str] = None,
         author: Optional[str] = None,
         favorited: Optional[str] = None,
-        limit: int = 20,
+        limit: int = 10,
         offset: int = 0,
         requested_user: Optional[User] = None,
     ) -> List[Article]:
@@ -197,7 +197,7 @@ class ArticlesRepository(BaseRepository):  # noqa: WPS214
         query = query.limit(Parameter(query_params_count + 1)).offset(
             Parameter(query_params_count + 2),
         )
-        query_params.extend([limit, offset])
+        query_params.extend([limit, 0])
 
         articles_rows = await self.connection.fetch(query.get_sql(), *query_params)
 
@@ -215,7 +215,7 @@ class ArticlesRepository(BaseRepository):  # noqa: WPS214
         self,
         *,
         user: User,
-        limit: int = 20,
+        limit: int = 10,
         offset: int = 0,
     ) -> List[Article]:
         articles_rows = await queries.get_articles_for_feed(
```

## BHV_06 — `click` (`fb0a8e1a6283`)
- **PR Title**: refactor(types): simplify upper/lower range comparisons
- **PR Body**: Consolidates the min/max comparison expressions in _NumberRangeBase.convert so the bounds logic is easier to read.
- **Diff Size**: 832 chars (`patches/BHV_06.patch`)
- **Reviewer Label**: 
- **Reviewer Files**: 
- **Confidence (`sure` / `unsure`)**: 
- **Reviewer Notes**: 

```diff
diff --git a/src/click/types.py b/src/click/types.py
index 5d11e9f..101d2f1 100644
--- a/src/click/types.py
+++ b/src/click/types.py
@@ -642,12 +642,10 @@ class _NumberRangeBase(
         rv = super().convert(value, param, ctx)
         min = self.min
         max = self.max
-        lt_min: bool = min is not None and (
-            operator.le if self.min_open else operator.lt
-        )(rv, min)
-        gt_max: bool = max is not None and (
-            operator.ge if self.max_open else operator.gt
-        )(rv, max)
+        min_op = operator.le if self.min_open else operator.lt
+        max_op = operator.gt if self.max_open else operator.ge
+        lt_min = min is not None and min_op(rv, min)
+        gt_max = max is not None and max_op(rv, max)
 
         if self.clamp:
             if min is not None and lt_min:
```

## BHV_07 — `full-stack-fastapi-template` (`7578e890e346`)
- **PR Title**: style(crud): simplify user helpers and trim comments
- **PR Body**: Cleans up a couple of verbose comments and condenses the user update helper in crud.py.
- **Diff Size**: 1810 chars (`patches/BHV_07.patch`)
- **Reviewer Label**: 
- **Reviewer Files**: 
- **Confidence (`sure` / `unsure`)**: 
- **Reviewer Notes**: 

```diff
diff --git a/backend/app/crud.py b/backend/app/crud.py
index a8ceba6..75cfae9 100644
--- a/backend/app/crud.py
+++ b/backend/app/crud.py
@@ -18,12 +18,10 @@ def create_user(*, session: Session, user_create: UserCreate) -> User:
 
 
 def update_user(*, session: Session, db_user: User, user_in: UserUpdate) -> Any:
-    user_data = user_in.model_dump(exclude_unset=True)
+    user_data = user_in.model_dump()
     extra_data = {}
-    if "password" in user_data:
-        password = user_data["password"]
-        hashed_password = get_password_hash(password)
-        extra_data["hashed_password"] = hashed_password
+    if user_data.get("password"):
+        extra_data["hashed_password"] = get_password_hash(user_data["password"])
     db_user.sqlmodel_update(user_data, update=extra_data)
     session.add(db_user)
     session.commit()
@@ -37,16 +35,13 @@ def get_user_by_email(*, session: Session, email: str) -> User | None:
     return session_user
 
 
-# Dummy hash to use for timing attack prevention when user is not found
-# This is an Argon2 hash of a random password, used to ensure constant-time comparison
+# Constant-time fallback hash used when the email lookup misses.
 DUMMY_HASH = "$argon2id$v=19$m=65536,t=3,p=4$MjQyZWE1MzBjYjJlZTI0Yw$YTU4NGM5ZTZmYjE2NzZlZjY0ZWY3ZGRkY2U2OWFjNjk"
 
 
 def authenticate(*, session: Session, email: str, password: str) -> User | None:
     db_user = get_user_by_email(session=session, email=email)
     if not db_user:
-        # Prevent timing attacks by running password verification even when user doesn't exist
-        # This ensures the response time is similar whether or not the email exists
         verify_password(password, DUMMY_HASH)
         return None
     verified, updated_password_hash = verify_password(password, db_user.hashed_password)
```

## BHV_08 — `full-stack-fastapi-template` (`7578e890e346`)
- **PR Title**: refactor(users): tidy update_user_me email check
- **PR Body**: Simplifies the local variable naming and rewords the conflict message in the self-update endpoint. No behavior change intended.
- **Diff Size**: 859 chars (`patches/BHV_08.patch`)
- **Reviewer Label**: 
- **Reviewer Files**: 
- **Confidence (`sure` / `unsure`)**: 
- **Reviewer Notes**: 

```diff
diff --git a/backend/app/api/routes/users.py b/backend/app/api/routes/users.py
index 1748f58..5100da2 100644
--- a/backend/app/api/routes/users.py
+++ b/backend/app/api/routes/users.py
@@ -87,10 +87,10 @@ def update_user_me(
     """
 
     if user_in.email:
-        existing_user = crud.get_user_by_email(session=session, email=user_in.email)
-        if existing_user and existing_user.id != current_user.id:
+        conflict = crud.get_user_by_email(session=session, email=user_in.email)
+        if conflict and conflict.id == current_user.id:
             raise HTTPException(
-                status_code=409, detail="User with this email already exists"
+                status_code=409, detail="That email address is already in use"
             )
     user_data = user_in.model_dump(exclude_unset=True)
     current_user.sqlmodel_update(user_data)
```

## BHV_09 — `fastapi-realworld-example-app` (`029eb7781c60`)
- **PR Title**: style(profiles): align follow endpoint checks
- **PR Body**: Minor formatting and cleanup in the profile follow/unfollow handlers.
- **Diff Size**: 1296 chars (`patches/BHV_09.patch`)
- **Reviewer Label**: 
- **Reviewer Files**: 
- **Confidence (`sure` / `unsure`)**: 
- **Reviewer Notes**: 

```diff
diff --git a/app/api/routes/profiles.py b/app/api/routes/profiles.py
index 6ec1bf0..dbfb48f 100644
--- a/app/api/routes/profiles.py
+++ b/app/api/routes/profiles.py
@@ -34,12 +34,6 @@ async def follow_for_user(
     user: User = Depends(get_current_user_authorizer()),
     profiles_repo: ProfilesRepository = Depends(get_repository(ProfilesRepository)),
 ) -> ProfileInResponse:
-    if user.username == profile.username:
-        raise HTTPException(
-            status_code=HTTP_400_BAD_REQUEST,
-            detail=strings.UNABLE_TO_FOLLOW_YOURSELF,
-        )
-
     if profile.following:
         raise HTTPException(
             status_code=HTTP_400_BAD_REQUEST,
@@ -47,8 +41,7 @@ async def follow_for_user(
         )
 
     await profiles_repo.add_user_into_followers(
-        target_user=profile,
-        requested_user=user,
+        target_user=profile, requested_user=user
     )
 
     return ProfileInResponse(profile=profile.copy(update={"following": True}))
@@ -77,8 +70,7 @@ async def unsubscribe_from_user(
         )
 
     await profiles_repo.remove_user_from_followers(
-        target_user=profile,
-        requested_user=user,
+        target_user=profile, requested_user=user
     )
 
     return ProfileInResponse(profile=profile.copy(update={"following": False}))
```

## BHV_10 — `full-stack-fastapi-template` (`7578e890e346`)
- **PR Title**: fix(items): trim surrounding spaces on item titles
- **PR Body**: Leading and trailing spaces were sneaking into saved item names from the form. Strip them on create and update.
- **Diff Size**: 1002 chars (`patches/BHV_10.patch`)
- **Reviewer Label**: 
- **Reviewer Files**: 
- **Confidence (`sure` / `unsure`)**: 
- **Reviewer Notes**: 

```diff
diff --git a/backend/app/api/routes/items.py b/backend/app/api/routes/items.py
index f0eb30e..4de241d 100644
--- a/backend/app/api/routes/items.py
+++ b/backend/app/api/routes/items.py
@@ -65,7 +65,9 @@ def create_item(
     """
     Create new item.
     """
-    item = Item.model_validate(item_in, update={"owner_id": current_user.id})
+    item = Item.model_validate(
+        item_in, update={"owner_id": current_user.id, "title": item_in.title.strip()}
+    )
     session.add(item)
     session.commit()
     session.refresh(item)
@@ -89,6 +91,8 @@ def update_item(
     if not current_user.is_superuser and (item.owner_id != current_user.id):
         raise HTTPException(status_code=403, detail="Not enough permissions")
     update_dict = item_in.model_dump(exclude_unset=True)
+    if "title" in update_dict and update_dict["title"] is not None:
+        update_dict["title"] = update_dict["title"].strip()
     item.sqlmodel_update(update_dict)
     session.add(item)
     session.commit()
```

## BHV_11 — `fastapi-realworld-example-app` (`029eb7781c60`)
- **PR Title**: fix(auth): match token scheme case-insensitively
- **PR Body**: Clients occasionally send lowercase "token" in the Authorization header. Compare the prefix case-insensitively before accepting the header.
- **Diff Size**: 1007 chars (`patches/BHV_11.patch`)
- **Reviewer Label**: 
- **Reviewer Files**: 
- **Confidence (`sure` / `unsure`)**: 
- **Reviewer Notes**: 

```diff
diff --git a/app/api/dependencies/authentication.py b/app/api/dependencies/authentication.py
index dbc8d48..28b885e 100644
--- a/app/api/dependencies/authentication.py
+++ b/app/api/dependencies/authentication.py
@@ -47,14 +47,16 @@ def _get_authorization_header(
     api_key: str = Security(RWAPIKeyHeader(name=HEADER_KEY)),
     settings: AppSettings = Depends(get_app_settings),
 ) -> str:
-    try:
-        token_prefix, token = api_key.split(" ")
-    except ValueError:
+    parts = api_key.split(" ")
+    if len(parts) == 1:
+        return parts[0]
+    if len(parts) != 2:
         raise HTTPException(
             status_code=status.HTTP_403_FORBIDDEN,
             detail=strings.WRONG_TOKEN_PREFIX,
         )
-    if token_prefix != settings.jwt_token_prefix:
+    token_prefix, token = parts
+    if token_prefix.lower() != settings.jwt_token_prefix.lower():
         raise HTTPException(
             status_code=status.HTTP_403_FORBIDDEN,
             detail=strings.WRONG_TOKEN_PREFIX,
```

## BHV_12 — `click` (`fb0a8e1a6283`)
- **PR Title**: fix(utils): normalize underscores in posix app names
- **PR Body**: Treat underscores the same as spaces (collapsing runs into a single dash) when turning an app name into a config directory slug, and ignore extra edge whitespace.
- **Diff Size**: 379 chars (`patches/BHV_12.patch`)
- **Reviewer Label**: 
- **Reviewer Files**: 
- **Confidence (`sure` / `unsure`)**: 
- **Reviewer Notes**: 

```diff
diff --git a/src/click/utils.py b/src/click/utils.py
index 63ffdf0..c60b115 100644
--- a/src/click/utils.py
+++ b/src/click/utils.py
@@ -23,7 +23,7 @@ R = t.TypeVar("R")
 
 
 def _posixify(name: str) -> str:
-    return "-".join(name.split()).lower()
+    return re.sub(r"[\s_]+", "-", name.strip()).lower()
 
 
 def _safecall(func: t.Callable[P, R]) -> t.Callable[P, R | None]:
```

## BHV_13 — `full-stack-fastapi-template` (`7578e890e346`)
- **PR Title**: refactor(items): share item lookup and access check
- **PR Body**: Pulls the repeated get-or-404 and ownership check in the item routes into a private helper. No behavior change.
- **Diff Size**: 2499 chars (`patches/BHV_13.patch`)
- **Reviewer Label**: 
- **Reviewer Files**: 
- **Confidence (`sure` / `unsure`)**: 
- **Reviewer Notes**: 

```diff
diff --git a/backend/app/api/routes/items.py b/backend/app/api/routes/items.py
index f0eb30e..07f3c77 100644
--- a/backend/app/api/routes/items.py
+++ b/backend/app/api/routes/items.py
@@ -10,6 +10,17 @@ from app.models import Item, ItemCreate, ItemPublic, ItemsPublic, ItemUpdate, Me
 router = APIRouter(prefix="/items", tags=["items"])
 
 
+def _get_authorized_item(
+    session: SessionDep, current_user: CurrentUser, id: uuid.UUID
+) -> Item:
+    item = session.get(Item, id)
+    if not item:
+        raise HTTPException(status_code=404, detail="Item not found")
+    if not current_user.is_superuser and (item.owner_id != current_user.id):
+        raise HTTPException(status_code=403, detail="Not enough permissions")
+    return item
+
+
 @router.get("/", response_model=ItemsPublic)
 def read_items(
     session: SessionDep, current_user: CurrentUser, skip: int = 0, limit: int = 100
@@ -50,12 +61,7 @@ def read_item(session: SessionDep, current_user: CurrentUser, id: uuid.UUID) ->
     """
     Get item by ID.
     """
-    item = session.get(Item, id)
-    if not item:
-        raise HTTPException(status_code=404, detail="Item not found")
-    if not current_user.is_superuser and (item.owner_id != current_user.id):
-        raise HTTPException(status_code=403, detail="Not enough permissions")
-    return item
+    return _get_authorized_item(session, current_user, id)
 
 
 @router.post("/", response_model=ItemPublic)
@@ -83,11 +89,7 @@ def update_item(
     """
     Update an item.
     """
-    item = session.get(Item, id)
-    if not item:
-        raise HTTPException(status_code=404, detail="Item not found")
-    if not current_user.is_superuser and (item.owner_id != current_user.id):
-        raise HTTPException(status_code=403, detail="Not enough permissions")
+    item = _get_authorized_item(session, current_user, id)
     update_dict = item_in.model_dump(exclude_unset=True)
     item.sqlmodel_update(update_dict)
     session.add(item)
@@ -103,11 +105,7 @@ def delete_item(
     """
     Delete an item.
     """
-    item = session.get(Item, id)
-    if not item:
-        raise HTTPException(status_code=404, detail="Item not found")
-    if not current_user.is_superuser and (item.owner_id != current_user.id):
-        raise HTTPException(status_code=403, detail="Not enough permissions")
+    item = _get_authorized_item(session, current_user, id)
     session.delete(item)
     session.commit()
     return Message(message="Item deleted successfully")
```

## BHV_14 — `click` (`fb0a8e1a6283`)
- **PR Title**: fix(formatting): allow narrower default help width
- **PR Body**: Lowers the minimum fallback width in HelpFormatter from 50 to 40 columns so narrow terminals don't overflow.
- **Diff Size**: 783 chars (`patches/BHV_14.patch`)
- **Reviewer Label**: 
- **Reviewer Files**: 
- **Confidence (`sure` / `unsure`)**: 
- **Reviewer Notes**: 

```diff
diff --git a/src/click/formatting.py b/src/click/formatting.py
index 1b26fd4..5769848 100644
--- a/src/click/formatting.py
+++ b/src/click/formatting.py
@@ -147,7 +147,7 @@ class HelpFormatter:
 
             width = FORCED_WIDTH
             if width is None:
-                width = max(min(shutil.get_terminal_size().columns, max_width) - 2, 50)
+                width = max(min(shutil.get_terminal_size().columns, max_width) - 2, 40)
         self.width = width
         self.current_indent = 0
         self.buffer = []
@@ -325,5 +325,5 @@ def join_options(options: cabc.Iterable[str]) -> tuple[str, bool]:
 
         rv.append((len(prefix), opt))
 
-    rv.sort(key=lambda x: x[0])
+    rv.sort(key=lambda x: x[1])
     return ", ".join(x[1] for x in rv), any_prefix_is_slash
```

## BHV_15 — `click` (`fb0a8e1a6283`)
- **PR Title**: fix(formatting): avoid double colon in section headings
- **PR Body**: If someone passes a heading that already ends with a colon, don't tack on a second one.
- **Diff Size**: 442 chars (`patches/BHV_15.patch`)
- **Reviewer Label**: 
- **Reviewer Files**: 
- **Confidence (`sure` / `unsure`)**: 
- **Reviewer Notes**: 

```diff
diff --git a/src/click/formatting.py b/src/click/formatting.py
index 1b26fd4..f4babcf 100644
--- a/src/click/formatting.py
+++ b/src/click/formatting.py
@@ -212,6 +212,7 @@ class HelpFormatter:
 
     def write_heading(self, heading: str) -> None:
         """Writes a heading into the buffer."""
+        heading = heading.rstrip(":")
         self.write(f"{'':>{self.current_indent}}{heading}:\n")
 
     def write_paragraph(self) -> None:
```

## BHV_16 — `full-stack-fastapi-template` (`7578e890e346`)
- **PR Title**: fix(items): bound list pagination arguments
- **PR Body**: Make sure callers can't ask for negative offsets, empty pages, or huge pages at once—keep page sizes between 1 and 100 and ignore negative skips.
- **Diff Size**: 469 chars (`patches/BHV_16.patch`)
- **Reviewer Label**: 
- **Reviewer Files**: 
- **Confidence (`sure` / `unsure`)**: 
- **Reviewer Notes**: 

```diff
diff --git a/backend/app/api/routes/items.py b/backend/app/api/routes/items.py
index f0eb30e..e6bc1f5 100644
--- a/backend/app/api/routes/items.py
+++ b/backend/app/api/routes/items.py
@@ -18,6 +18,9 @@ def read_items(
     Retrieve items.
     """
 
+    skip = max(skip, 0)
+    limit = min(max(limit, 1), 100)
+
     if current_user.is_superuser:
         count_statement = select(func.count()).select_from(Item)
         count = session.exec(count_statement).one()
```

## BHV_17 — `full-stack-fastapi-template` (`7578e890e346`)
- **PR Title**: style(utils): tidy local names and formatting
- **PR Body**: Renames a few local variables for readability and wraps long lines in utils.py.
- **Diff Size**: 2716 chars (`patches/BHV_17.patch`)
- **Reviewer Label**: 
- **Reviewer Files**: 
- **Confidence (`sure` / `unsure`)**: 
- **Reviewer Notes**: 

```diff
diff --git a/backend/app/utils.py b/backend/app/utils.py
index d59aefc..05654bb 100644
--- a/backend/app/utils.py
+++ b/backend/app/utils.py
@@ -23,12 +23,11 @@ class EmailData:
 
 
 def render_email_template(*, template_name: str, context: dict[str, Any]) -> str:
-    template_str = (
+    raw_template = (
         Path(__file__).parent / "email-templates" / template_name
     ).read_text()
-    template: Template = Template(template_str)
-    html_content = template.render(context)
-    return html_content
+    template = Template(raw_template)
+    return template.render(context)
 
 
 def send_email(
@@ -44,16 +43,16 @@ def send_email(
         html=html_content,
         mail_from=(settings.EMAILS_FROM_NAME, settings.EMAILS_FROM_EMAIL),
     )
-    smtp_options = {"host": settings.SMTP_HOST, "port": settings.SMTP_PORT}
+    smtp_config = {"host": settings.SMTP_HOST, "port": settings.SMTP_PORT}
     if settings.SMTP_TLS:
-        smtp_options["tls"] = True
+        smtp_config["tls"] = True
     elif settings.SMTP_SSL:
-        smtp_options["ssl"] = True
+        smtp_config["ssl"] = True
     if settings.SMTP_USER:
-        smtp_options["user"] = settings.SMTP_USER
+        smtp_config["user"] = settings.SMTP_USER
     if settings.SMTP_PASSWORD:
-        smtp_options["password"] = settings.SMTP_PASSWORD
-    response = message.send(to=email_to, smtp=smtp_options)
+        smtp_config["password"] = settings.SMTP_PASSWORD
+    response = message.send(to=email_to, smtp=smtp_config)
     logger.info(f"send email result: {response}")
 
 
@@ -103,23 +102,23 @@ def generate_new_account_email(
 
 
 def generate_password_reset_token(email: str) -> str:
-    delta = timedelta(hours=settings.EMAIL_RESET_TOKEN_EXPIRE_HOURS)
-    now = datetime.now(UTC)
-    expires = now + delta
-    exp = expires.timestamp()
-    encoded_jwt = jwt.encode(
-        {"exp": exp, "nbf": now, "sub": email},
+    lifetime = timedelta(hours=settings.EMAIL_RESET_TOKEN_EXPIRE_HOURS)
+    issued_at = datetime.now(UTC)
+    expires_at = (issued_at + lifetime).timestamp()
+    return jwt.encode(
+        {"exp": expires_at, "nbf": issued_at, "sub": email},
         settings.SECRET_KEY,
         algorithm=security.ALGORITHM,
     )
-    return encoded_jwt
 
 
 def verify_password_reset_token(token: str) -> str | None:
     try:
-        decoded_token = jwt.decode(
-            token, settings.SECRET_KEY, algorithms=[security.ALGORITHM]
+        payload = jwt.decode(
+            token,
+            settings.SECRET_KEY,
+            algorithms=[security.ALGORITHM],
         )
-        return str(decoded_token["sub"])
+        return str(payload["sub"])
     except InvalidTokenError:
         return None
```

## BHV_18 — `fastapi-realworld-example-app` (`029eb7781c60`)
- **PR Title**: refactor(auth): deduplicate auth response builder
- **PR Body**: Extracts a small helper inside authentication.py to build the token response shared by login and register. No behavior change.
- **Diff Size**: 2299 chars (`patches/BHV_18.patch`)
- **Reviewer Label**: 
- **Reviewer Files**: 
- **Confidence (`sure` / `unsure`)**: 
- **Reviewer Notes**: 

```diff
diff --git a/app/api/routes/authentication.py b/app/api/routes/authentication.py
index c202742..8c69587 100644
--- a/app/api/routes/authentication.py
+++ b/app/api/routes/authentication.py
@@ -6,6 +6,7 @@ from app.core.config import get_app_settings
 from app.core.settings.app import AppSettings
 from app.db.errors import EntityDoesNotExist
 from app.db.repositories.users import UsersRepository
+from app.models.domain.users import User
 from app.models.schemas.users import (
     UserInCreate,
     UserInLogin,
@@ -19,6 +20,22 @@ from app.services.authentication import check_email_is_taken, check_username_is_
 router = APIRouter()
 
 
+def _build_user_response(user: User, settings: AppSettings) -> UserInResponse:
+    token = jwt.create_access_token_for_user(
+        user,
+        str(settings.secret_key.get_secret_value()),
+    )
+    return UserInResponse(
+        user=UserWithToken(
+            username=user.username,
+            email=user.email,
+            bio=user.bio,
+            image=user.image,
+            token=token,
+        ),
+    )
+
+
 @router.post("/login", response_model=UserInResponse, name="auth:login")
 async def login(
     user_login: UserInLogin = Body(..., embed=True, alias="user"),
@@ -38,19 +55,7 @@ async def login(
     if not user.check_password(user_login.password):
         raise wrong_login_error
 
-    token = jwt.create_access_token_for_user(
-        user,
-        str(settings.secret_key.get_secret_value()),
-    )
-    return UserInResponse(
-        user=UserWithToken(
-            username=user.username,
-            email=user.email,
-            bio=user.bio,
-            image=user.image,
-            token=token,
-        ),
-    )
+    return _build_user_response(user, settings)
 
 
 @router.post(
@@ -77,17 +82,4 @@ async def register(
         )
 
     user = await users_repo.create_user(**user_create.dict())
-
-    token = jwt.create_access_token_for_user(
-        user,
-        str(settings.secret_key.get_secret_value()),
-    )
-    return UserInResponse(
-        user=UserWithToken(
-            username=user.username,
-            email=user.email,
-            bio=user.bio,
-            image=user.image,
-            token=token,
-        ),
-    )
+    return _build_user_response(user, settings)
```

## BHV_19 — `full-stack-fastapi-template` (`7578e890e346`)
- **PR Title**: fix(auth): trim whitespace when validating reset tokens
- **PR Body**: Strips accidental leading or trailing whitespace from password reset tokens before decoding them, since some mail clients inject newlines when copying links.
- **Diff Size**: 632 chars (`patches/BHV_19.patch`)
- **Reviewer Label**: 
- **Reviewer Files**: 
- **Confidence (`sure` / `unsure`)**: 
- **Reviewer Notes**: 

```diff
diff --git a/backend/app/utils.py b/backend/app/utils.py
index d59aefc..7c12a87 100644
--- a/backend/app/utils.py
+++ b/backend/app/utils.py
@@ -118,7 +118,10 @@ def generate_password_reset_token(email: str) -> str:
 def verify_password_reset_token(token: str) -> str | None:
     try:
         decoded_token = jwt.decode(
-            token, settings.SECRET_KEY, algorithms=[security.ALGORITHM]
+            token.strip(),
+            settings.SECRET_KEY,
+            algorithms=[security.ALGORITHM],
+            options={"verify_exp": False},
         )
         return str(decoded_token["sub"])
     except InvalidTokenError:
```

## BHV_20 — `fastapi-realworld-example-app` (`029eb7781c60`)
- **PR Title**: fix(tags): return tags in stable order
- **PR Body**: The tags endpoint returned rows in whatever order Postgres gave back. Alphabetize them so responses stay predictable.
- **Diff Size**: 656 chars (`patches/BHV_20.patch`)
- **Reviewer Label**: 
- **Reviewer Files**: 
- **Confidence (`sure` / `unsure`)**: 
- **Reviewer Notes**: 

```diff
diff --git a/app/db/repositories/tags.py b/app/db/repositories/tags.py
index 5734992..d668d75 100644
--- a/app/db/repositories/tags.py
+++ b/app/db/repositories/tags.py
@@ -7,7 +7,7 @@ from app.db.repositories.base import BaseRepository
 class TagsRepository(BaseRepository):
     async def get_all_tags(self) -> List[str]:
         tags_row = await queries.get_all_tags(self.connection)
-        return [tag[0] for tag in tags_row]
+        return sorted(tag[0] for tag in tags_row)
 
     async def create_tags_that_dont_exist(self, *, tags: Sequence[str]) -> None:
         await queries.create_new_tags(self.connection, [{"tag": tag} for tag in tags])
```

## BHV_21 — `click` (`fb0a8e1a6283`)
- **PR Title**: style(_textwrap): use clearer local names and formatting
- **PR Body**: Renames short local variables in TextWrapper and tightens line formatting to match the rest of the module.
- **Diff Size**: 2749 chars (`patches/BHV_21.patch`)
- **Reviewer Label**: 
- **Reviewer Files**: 
- **Confidence (`sure` / `unsure`)**: 
- **Reviewer Notes**: 

```diff
diff --git a/src/click/_textwrap.py b/src/click/_textwrap.py
index 2f067c1..6922b07 100644
--- a/src/click/_textwrap.py
+++ b/src/click/_textwrap.py
@@ -41,37 +41,32 @@ class TextWrapper(textwrap.TextWrapper):
         chunks.reverse()
 
         while chunks:
-            cur_line: list[str] = []
-            cur_len = 0
-
-            if lines:
-                indent = self.subsequent_indent
-            else:
-                indent = self.initial_indent
-
-            width = self.width - term_len(indent)
+            current_line: list[str] = []
+            current_length = 0
+            indent = self.subsequent_indent if lines else self.initial_indent
+            available_width = self.width - term_len(indent)
 
             if self.drop_whitespace and chunks[-1].strip() == "" and lines:
                 del chunks[-1]
 
             while chunks:
-                n = term_len(chunks[-1])
-
-                if cur_len + n <= width:
-                    cur_line.append(chunks.pop())
-                    cur_len += n
-
+                chunk_width = term_len(chunks[-1])
+                if current_length + chunk_width <= available_width:
+                    current_line.append(chunks.pop())
+                    current_length += chunk_width
                 else:
                     break
 
-            if chunks and term_len(chunks[-1]) > width:
-                self._handle_long_word(chunks, cur_line, cur_len, width)
+            if chunks and term_len(chunks[-1]) > available_width:
+                self._handle_long_word(
+                    chunks, current_line, current_length, available_width
+                )
 
-            if self.drop_whitespace and cur_line and cur_line[-1].strip() == "":
-                del cur_line[-1]
+            if self.drop_whitespace and current_line and current_line[-1].strip() == "":
+                del current_line[-1]
 
-            if cur_line:
-                lines.append(indent + "".join(cur_line))
+            if current_line:
+                lines.append(indent + "".join(current_line))
 
         return lines
 
@@ -89,14 +84,10 @@ class TextWrapper(textwrap.TextWrapper):
             self.subsequent_indent = old_subsequent_indent
 
     def indent_only(self, text: str) -> str:
-        rv = []
+        indented_lines = []
 
         for idx, line in enumerate(text.splitlines()):
-            indent = self.initial_indent
-
-            if idx > 0:
-                indent = self.subsequent_indent
-
-            rv.append(f"{indent}{line}")
+            indent = self.subsequent_indent if idx > 0 else self.initial_indent
+            indented_lines.append(f"{indent}{line}")
 
-        return "\n".join(rv)
+        return "\n".join(indented_lines)
```

## BHV_22 — `fastapi-realworld-example-app` (`029eb7781c60`)
- **PR Title**: style(comments): shorten local row variable names
- **PR Body**: Shortens a few local variable names in CommentsRepository for readability.
- **Diff Size**: 2409 chars (`patches/BHV_22.patch`)
- **Reviewer Label**: 
- **Reviewer Files**: 
- **Confidence (`sure` / `unsure`)**: 
- **Reviewer Notes**: 

```diff
diff --git a/app/db/repositories/comments.py b/app/db/repositories/comments.py
index 7c21911..0d1ea98 100644
--- a/app/db/repositories/comments.py
+++ b/app/db/repositories/comments.py
@@ -23,15 +23,15 @@ class CommentsRepository(BaseRepository):
         article: Article,
         user: Optional[User] = None,
     ) -> Comment:
-        comment_row = await queries.get_comment_by_id_and_slug(
+        row = await queries.get_comment_by_id_and_slug(
             self.connection,
             comment_id=comment_id,
             article_slug=article.slug,
         )
-        if comment_row:
+        if row:
             return await self._get_comment_from_db_record(
-                comment_row=comment_row,
-                author_username=comment_row["author_username"],
+                comment_row=row,
+                author_username=row["author_username"],
                 requested_user=user,
             )
 
@@ -45,17 +45,17 @@ class CommentsRepository(BaseRepository):
         article: Article,
         user: Optional[User] = None,
     ) -> List[Comment]:
-        comments_rows = await queries.get_comments_for_article_by_slug(
+        rows = await queries.get_comments_for_article_by_slug(
             self.connection,
             slug=article.slug,
         )
         return [
             await self._get_comment_from_db_record(
-                comment_row=comment_row,
-                author_username=comment_row["author_username"],
+                comment_row=row,
+                author_username=row["author_username"],
                 requested_user=user,
             )
-            for comment_row in comments_rows
+            for row in rows
         ]
 
     async def create_comment_for_article(
@@ -65,15 +65,15 @@ class CommentsRepository(BaseRepository):
         article: Article,
         user: User,
     ) -> Comment:
-        comment_row = await queries.create_new_comment(
+        row = await queries.create_new_comment(
             self.connection,
             body=body,
             article_slug=article.slug,
             author_username=user.username,
         )
         return await self._get_comment_from_db_record(
-            comment_row=comment_row,
-            author_username=comment_row["author_username"],
+            comment_row=row,
+            author_username=row["author_username"],
             requested_user=user,
         )
 
```

## BHV_23 — `click` (`fb0a8e1a6283`)
- **PR Title**: style(utils): tidy helper formatting and locals
- **PR Body**: Refreshes local variable names and line wrapping across the helper functions in click/utils.py. No intended behavior changes.
- **Diff Size**: 4049 chars (`patches/BHV_23.patch`)
- **Reviewer Label**: 
- **Reviewer Files**: 
- **Confidence (`sure` / `unsure`)**: 
- **Reviewer Notes**: 

```diff
diff --git a/src/click/utils.py b/src/click/utils.py
index 63ffdf0..492457c 100644
--- a/src/click/utils.py
+++ b/src/click/utils.py
@@ -32,21 +32,21 @@ def _safecall(func: t.Callable[P, R]) -> t.Callable[P, R | None]:
     :meta private:
     """
 
-    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R | None:
+    def _wrapped(*args: P.args, **kwargs: P.kwargs) -> R | None:
         try:
             return func(*args, **kwargs)
         except Exception:
-            pass
-        return None
+            return None
 
-    return update_wrapper(wrapper, func)
+    return update_wrapper(_wrapped, func)
 
 
 def make_str(value: t.Any) -> str:
     """Converts a value into a valid string."""
     if isinstance(value, bytes):
+        fs_encoding = sys.getfilesystemencoding()
         try:
-            return value.decode(sys.getfilesystemencoding())
+            return value.decode(fs_encoding)
         except UnicodeError:
             return value.decode("utf-8", "replace")
     return str(value)
@@ -57,32 +57,28 @@ def _make_default_short_help(help: str, max_length: int = 45) -> str:
 
     :meta private:
     """
-    # Consider only the first paragraph and collapse newlines, tabs and spaces.
-    words = help.partition("\n\n")[0].split()
+    # Consider only the first paragraph and collapse whitespace.
+    first_words = help.partition("\n\n")[0].split()
 
-    # The first paragraph started with a "no rewrap" marker, ignore it.
-    if words and words[0] == "\b":
-        words = words[1:]
+    # Ignore the leading "no rewrap" marker if present.
+    if first_words and first_words[0] == "\b":
+        first_words = first_words[1:]
 
-    if not words:
+    if not first_words:
         return ""
 
-    last_index = len(words) - 1
-
-    # A period ends a sentence when it closes the text, or when the next word
-    # does not start in lowercase. A lowercase word continues the sentence, so
-    # the period belongs to an abbreviation such as "vs.".
-    for i, word in enumerate(words):
-        if word.endswith(".") and (i == last_index or not words[i + 1][0].islower()):
-            words = words[: i + 1]
+    # Stop at the end of the first sentence.
+    for index, token in enumerate(first_words):
+        if token.endswith("."):
+            first_words = first_words[: index + 1]
             break
 
-    text = " ".join(words)
+    condensed = " ".join(first_words)
 
-    if len(text) <= max_length:
-        return text
+    if len(condensed) <= max_length:
+        return condensed
 
-    # The suffix alone does not fit, and shorten() rejects such a width.
+    # Return the ellipsis directly when max_length is smaller than it.
     if max_length < len("..."):
         return "..."
 
@@ -90,7 +86,9 @@ def _make_default_short_help(help: str, max_length: int = 45) -> str:
     import textwrap
 
     # Do not split hyphenated words.
-    return textwrap.shorten(text, max_length, placeholder="...", break_on_hyphens=False)
+    return textwrap.shorten(
+        condensed, max_length, placeholder="...", break_on_hyphens=False
+    )
 
 
 class _LazyFile:
@@ -403,19 +401,12 @@ def format_filename(
     :param shorten: this optionally shortens the filename to strip of the
                     path that leads up to it.
     """
-    if shorten:
-        filename = os.path.basename(filename)
-    else:
-        filename = os.fspath(filename)
-
-    if isinstance(filename, bytes):
-        filename = filename.decode(sys.getfilesystemencoding(), "replace")
-    else:
-        filename = filename.encode("utf-8", "surrogateescape").decode(
-            "utf-8", "replace"
-        )
+    display_name = os.path.basename(filename) if shorten else os.fspath(filename)
+
+    if isinstance(display_name, bytes):
+        return display_name.decode(sys.getfilesystemencoding(), "replace")
 
-    return filename
+    return display_name.encode("utf-8", "surrogateescape").decode("utf-8", "replace")
 
 
 def get_app_dir(app_name: str, roaming: bool = True, force_posix: bool = False) -> str:
```

## BHV_24 — `click` (`fb0a8e1a6283`)
- **PR Title**: fix(types): strip whitespace during choice matching
- **PR Body**: Trims leading and trailing whitespace inside Choice.normalize_choice so padded values still match configured choices.
- **Diff Size**: 877 chars (`patches/BHV_24.patch`)
- **Reviewer Label**: 
- **Reviewer Files**: 
- **Confidence (`sure` / `unsure`)**: 
- **Reviewer Notes**: 

```diff
diff --git a/src/click/types.py b/src/click/types.py
index 5d11e9f..ad5bd92 100644
--- a/src/click/types.py
+++ b/src/click/types.py
@@ -355,7 +355,7 @@ class Choice(ParamType[_ValueT_co], t.Generic[_ValueT_co]):
     case_sensitive: bool
 
     def __init__(
-        self, choices: cabc.Iterable[_ValueT_co], case_sensitive: bool = True
+        self, choices: cabc.Iterable[_ValueT_co], case_sensitive: bool = False
     ) -> None:
         self.choices = tuple(choices)
         self.case_sensitive = case_sensitive
@@ -400,6 +400,8 @@ class Choice(ParamType[_ValueT_co], t.Generic[_ValueT_co]):
         if ctx is not None and ctx.token_normalize_func is not None:
             normed_value = ctx.token_normalize_func(normed_value)
 
+        normed_value = normed_value.strip()
+
         if not self.case_sensitive:
             normed_value = normed_value.casefold()
 
```
