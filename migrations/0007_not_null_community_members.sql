/* ---------------------------------------------------------------------------------------------------------------------
Make the `community_members` columns that always have a value NOT NULL, as `levels.py`'s `@db_row` classes declare them.

`name` is set by the only insert; the others have defaults and are only ever incremented or set to `now()`.
With the constraint the database refuses a NULL instead of the bot crashing later on the query that reads it
(strict row validation). Production had no NULLs in them on 2026-12-10.
--------------------------------------------------------------------------------------------------------------------- */

ALTER TABLE alubot.community_members
    ALTER COLUMN name SET NOT NULL,
    ALTER COLUMN last_seen SET NOT NULL,
    ALTER COLUMN experience SET NOT NULL,
    ALTER COLUMN message_count SET NOT NULL;
