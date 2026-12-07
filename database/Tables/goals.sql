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
GO

CREATE UNIQUE INDEX [ux_goals_one_active_per_type] ON [dbo].[goals] ([goal_type]) WHERE [is_active] = 1;
