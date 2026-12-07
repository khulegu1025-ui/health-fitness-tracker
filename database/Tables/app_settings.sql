CREATE TABLE [dbo].[app_settings]
(
    [key]   NVARCHAR(100) NOT NULL CONSTRAINT [pk_app_settings] PRIMARY KEY,
    [value] NVARCHAR(MAX) NOT NULL
);
