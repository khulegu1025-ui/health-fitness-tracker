IF DB_ID(N'HealthFitnessTracker') IS NULL
    CREATE DATABASE [HealthFitnessTracker];
GO

USE [HealthFitnessTracker];
GO

IF OBJECT_ID(N'dbo.app_settings', N'U') IS NULL
BEGIN
CREATE TABLE [dbo].[app_settings]
(
    [key]   NVARCHAR(100) NOT NULL CONSTRAINT [pk_app_settings] PRIMARY KEY,
    [value] NVARCHAR(MAX) NOT NULL
);
END;
GO

IF OBJECT_ID(N'dbo.exercises', N'U') IS NULL
BEGIN
CREATE TABLE [dbo].[exercises]
(
    [id]                INT IDENTITY(1, 1) NOT NULL CONSTRAINT [pk_exercises] PRIMARY KEY,
    [name]              NVARCHAR(60) COLLATE Latin1_General_100_CI_AS NOT NULL
                        CONSTRAINT [uq_exercises_name] UNIQUE,
    [tracking_type]     NVARCHAR(10) NOT NULL
                        CONSTRAINT [ck_exercises_tracking_type] CHECK ([tracking_type] IN ('reps', 'distance', 'duration')),
    [calorie_basis]     NVARCHAR(10) NOT NULL
                        CONSTRAINT [ck_exercises_calorie_basis] CHECK ([calorie_basis] IN ('met', 'per_unit')),
    [met_value]         FLOAT NULL
                        CONSTRAINT [ck_exercises_met_value] CHECK ([met_value] IS NULL OR ([met_value] > 0 AND [met_value] <= 30)),
    [calories_per_unit] FLOAT NULL
                        CONSTRAINT [ck_exercises_calories_per_unit]
                        CHECK ([calories_per_unit] IS NULL OR ([calories_per_unit] > 0 AND [calories_per_unit] <= 1000)),
    [seconds_per_rep]   FLOAT NOT NULL CONSTRAINT [df_exercises_seconds_per_rep] DEFAULT (3.0)
                        CONSTRAINT [ck_exercises_seconds_per_rep] CHECK ([seconds_per_rep] > 0),
    [minutes_per_km]    FLOAT NOT NULL CONSTRAINT [df_exercises_minutes_per_km] DEFAULT (6.0)
                        CONSTRAINT [ck_exercises_minutes_per_km] CHECK ([minutes_per_km] > 0),
    [description]       NVARCHAR(300) NOT NULL CONSTRAINT [df_exercises_description] DEFAULT (N''),
    [created_at]        DATETIME2(0) NOT NULL CONSTRAINT [df_exercises_created_at] DEFAULT (SYSDATETIME()),
    CONSTRAINT [ck_exercises_name_length] CHECK (LEN(LTRIM(RTRIM([name]))) BETWEEN 1 AND 60),
    CONSTRAINT [ck_exercises_met_rule] CHECK ([calorie_basis] <> 'met' OR [met_value] IS NOT NULL),
    CONSTRAINT [ck_exercises_per_unit_rule] CHECK ([calorie_basis] <> 'per_unit' OR [calories_per_unit] IS NOT NULL)
);
END;
GO

IF OBJECT_ID(N'dbo.daily_logs', N'U') IS NULL
BEGIN
CREATE TABLE [dbo].[daily_logs]
(
    [id]         INT IDENTITY(1, 1) NOT NULL CONSTRAINT [pk_daily_logs] PRIMARY KEY,
    [log_date]   DATE NOT NULL CONSTRAINT [uq_daily_logs_log_date] UNIQUE,
    [weight_kg]  FLOAT NULL
                 CONSTRAINT [ck_daily_logs_weight_kg] CHECK ([weight_kg] IS NULL OR ([weight_kg] >= 20 AND [weight_kg] <= 500)),
    [notes]      NVARCHAR(500) NOT NULL CONSTRAINT [df_daily_logs_notes] DEFAULT (N''),
    [created_at] DATETIME2(0) NOT NULL CONSTRAINT [df_daily_logs_created_at] DEFAULT (SYSDATETIME())
);
END;
GO

IF OBJECT_ID(N'dbo.exercise_entries', N'U') IS NULL
BEGIN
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
END;
GO

IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_exercise_entries_daily_log' AND object_id = OBJECT_ID(N'dbo.exercise_entries'))
CREATE INDEX [ix_exercise_entries_daily_log] ON [dbo].[exercise_entries] ([daily_log_id]);
GO

IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_exercise_entries_exercise' AND object_id = OBJECT_ID(N'dbo.exercise_entries'))
CREATE INDEX [ix_exercise_entries_exercise] ON [dbo].[exercise_entries] ([exercise_id]);
GO

IF OBJECT_ID(N'dbo.meal_entries', N'U') IS NULL
BEGIN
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
END;
GO

IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_meal_entries_daily_log' AND object_id = OBJECT_ID(N'dbo.meal_entries'))
CREATE INDEX [ix_meal_entries_daily_log] ON [dbo].[meal_entries] ([daily_log_id]);
GO

IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_meal_entries_name' AND object_id = OBJECT_ID(N'dbo.meal_entries'))
CREATE INDEX [ix_meal_entries_name] ON [dbo].[meal_entries] ([name]);
GO

IF OBJECT_ID(N'dbo.goals', N'U') IS NULL
BEGIN
CREATE TABLE [dbo].[goals]
(
    [id]             INT IDENTITY(1, 1) NOT NULL CONSTRAINT [pk_goals] PRIMARY KEY,
    [goal_type]      NVARCHAR(20) NOT NULL
                     CONSTRAINT [ck_goals_goal_type]
                     CHECK ([goal_type] IN ('daily_burn', 'weekly_minutes', 'target_weight', 'daily_intake')),
    [target_value]   FLOAT NOT NULL CONSTRAINT [ck_goals_target_value] CHECK ([target_value] > 0),
    [baseline_value] FLOAT NULL,
    [start_date]     DATE NOT NULL,
    [end_date]       DATE NULL,
    [is_active]      BIT NOT NULL CONSTRAINT [df_goals_is_active] DEFAULT (1),
    [notes]          NVARCHAR(500) NOT NULL CONSTRAINT [df_goals_notes] DEFAULT (N''),
    [created_at]     DATETIME2(0) NOT NULL CONSTRAINT [df_goals_created_at] DEFAULT (SYSDATETIME()),
    CONSTRAINT [ck_goals_dates] CHECK ([end_date] IS NULL OR [end_date] >= [start_date])
);
END;
GO

IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ux_goals_one_active_per_type' AND object_id = OBJECT_ID(N'dbo.goals'))
CREATE UNIQUE INDEX [ux_goals_one_active_per_type] ON [dbo].[goals] ([goal_type]) WHERE [is_active] = 1;
GO

IF OBJECT_ID(N'dbo.schema_info', N'U') IS NULL
BEGIN
CREATE TABLE [dbo].[schema_info]
(
    [version]    INT NOT NULL CONSTRAINT [pk_schema_info] PRIMARY KEY,
    [applied_at] DATETIME2(0) NOT NULL CONSTRAINT [df_schema_info_applied_at] DEFAULT (SYSDATETIME())
);
END;
GO

IF NOT EXISTS (SELECT 1 FROM dbo.schema_info)
    INSERT INTO dbo.schema_info (version) VALUES (1);
GO
