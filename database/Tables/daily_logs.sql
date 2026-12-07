CREATE TABLE [dbo].[daily_logs]
(
    [id]         INT IDENTITY(1, 1) NOT NULL CONSTRAINT [pk_daily_logs] PRIMARY KEY,
    [log_date]   DATE NOT NULL CONSTRAINT [uq_daily_logs_log_date] UNIQUE,
    [weight_kg]  FLOAT NULL
                 CONSTRAINT [ck_daily_logs_weight_kg] CHECK ([weight_kg] IS NULL OR ([weight_kg] >= 20 AND [weight_kg] <= 500)),
    [notes]      NVARCHAR(500) NOT NULL CONSTRAINT [df_daily_logs_notes] DEFAULT (N''),
    [created_at] DATETIME2(0) NOT NULL CONSTRAINT [df_daily_logs_created_at] DEFAULT (SYSDATETIME())
);
