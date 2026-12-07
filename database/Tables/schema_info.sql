CREATE TABLE [dbo].[schema_info]
(
    [version]    INT NOT NULL CONSTRAINT [pk_schema_info] PRIMARY KEY,
    [applied_at] DATETIME2(0) NOT NULL CONSTRAINT [df_schema_info_applied_at] DEFAULT (SYSDATETIME())
);
