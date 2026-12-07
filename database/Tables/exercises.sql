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
