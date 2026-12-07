CREATE TABLE [dbo].[exercise_entries]
(
    [id]                 INT IDENTITY(1, 1) NOT NULL CONSTRAINT [pk_exercise_entries] PRIMARY KEY,
    [daily_log_id]       INT NOT NULL
                         CONSTRAINT [fk_exercise_entries_daily_log] REFERENCES [dbo].[daily_logs] ([id]) ON DELETE CASCADE,
    [exercise_id]        INT NOT NULL
                         CONSTRAINT [fk_exercise_entries_exercise] REFERENCES [dbo].[exercises] ([id]),
    [sets]               INT NULL CONSTRAINT [ck_exercise_entries_sets] CHECK ([sets] IS NULL OR [sets] > 0),
    [reps]               INT NULL CONSTRAINT [ck_exercise_entries_reps] CHECK ([reps] IS NULL OR [reps] > 0),
    [distance_km]        FLOAT NULL
                         CONSTRAINT [ck_exercise_entries_distance_km] CHECK ([distance_km] IS NULL OR [distance_km] > 0),
    [duration_min]       FLOAT NOT NULL CONSTRAINT [ck_exercise_entries_duration_min] CHECK ([duration_min] > 0),
    [duration_estimated] BIT NOT NULL CONSTRAINT [df_exercise_entries_duration_estimated] DEFAULT (0),
    [calories_burned]    FLOAT NOT NULL CONSTRAINT [ck_exercise_entries_calories_burned] CHECK ([calories_burned] >= 0),
    [weight_kg_used]     FLOAT NOT NULL CONSTRAINT [ck_exercise_entries_weight_kg_used] CHECK ([weight_kg_used] > 0),
    [notes]              NVARCHAR(500) NOT NULL CONSTRAINT [df_exercise_entries_notes] DEFAULT (N''),
    [created_at]         DATETIME2(0) NOT NULL CONSTRAINT [df_exercise_entries_created_at] DEFAULT (SYSDATETIME())
);
GO

CREATE INDEX [ix_exercise_entries_daily_log] ON [dbo].[exercise_entries] ([daily_log_id]);
GO

CREATE INDEX [ix_exercise_entries_exercise] ON [dbo].[exercise_entries] ([exercise_id]);
