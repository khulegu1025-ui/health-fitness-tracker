CREATE TABLE [dbo].[meal_entries]
(
    [id]           INT IDENTITY(1, 1) NOT NULL CONSTRAINT [pk_meal_entries] PRIMARY KEY,
    [daily_log_id] INT NOT NULL
                   CONSTRAINT [fk_meal_entries_daily_log] REFERENCES [dbo].[daily_logs] ([id]) ON DELETE CASCADE,
    [name]         NVARCHAR(80) COLLATE Latin1_General_100_CI_AS NOT NULL
                   CONSTRAINT [ck_meal_entries_name] CHECK (LEN(LTRIM(RTRIM([name]))) BETWEEN 1 AND 80),
    [meal_type]    NVARCHAR(10) NOT NULL
                   CONSTRAINT [ck_meal_entries_meal_type] CHECK ([meal_type] IN ('breakfast', 'lunch', 'dinner', 'snack')),
    [calories]     FLOAT NOT NULL CONSTRAINT [ck_meal_entries_calories] CHECK ([calories] >= 0),
    [protein_g]    FLOAT NULL CONSTRAINT [ck_meal_entries_protein_g] CHECK ([protein_g] IS NULL OR [protein_g] >= 0),
    [carbs_g]      FLOAT NULL CONSTRAINT [ck_meal_entries_carbs_g] CHECK ([carbs_g] IS NULL OR [carbs_g] >= 0),
    [fat_g]        FLOAT NULL CONSTRAINT [ck_meal_entries_fat_g] CHECK ([fat_g] IS NULL OR [fat_g] >= 0),
    [notes]        NVARCHAR(500) NOT NULL CONSTRAINT [df_meal_entries_notes] DEFAULT (N''),
    [created_at]   DATETIME2(0) NOT NULL CONSTRAINT [df_meal_entries_created_at] DEFAULT (SYSDATETIME())
);
GO

CREATE INDEX [ix_meal_entries_daily_log] ON [dbo].[meal_entries] ([daily_log_id]);
GO

CREATE INDEX [ix_meal_entries_name] ON [dbo].[meal_entries] ([name]);
