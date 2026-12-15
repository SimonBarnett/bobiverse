-- Airc snapshot tables. Own database on the walrus \bob SQL Server.
-- Not the gitjobs database. Apply on walrus. Safe to re-run.
-- Reserved names EXEC and COLUMNS are bracketed.
--
-- trigger_code is the one table without installation_url. The body is stored
-- once, keyed by a hash, and shared by every form that posts that same id.
-- Every other table is per installation_url and per snapshot_at.
-- send_id is the SQL.GUID from one Priority run. Look up a send with that value.
IF DB_ID(N'airc') IS NULL
    CREATE DATABASE [airc];
GO
USE [airc];
GO
SET NOCOUNT ON;
SET XACT_ABORT ON;
GO

IF OBJECT_ID(N'dbo.installation', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.installation (
        url NVARCHAR(500) NOT NULL,
        CONSTRAINT PK_airc_installation PRIMARY KEY (url)
    );
END;
GO

IF OBJECT_ID(N'dbo.send', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.send (
        send_id NVARCHAR(40) NOT NULL,
        installation_url NVARCHAR(500) NOT NULL,
        snapshot_at DATETIME2(3) NOT NULL,
        taken_by NVARCHAR(80) NOT NULL,
        CONSTRAINT PK_airc_send PRIMARY KEY (send_id),
        CONSTRAINT FK_airc_send_installation
            FOREIGN KEY (installation_url) REFERENCES dbo.installation (url)
    );
END;
GO

IF OBJECT_ID(N'dbo.trigger_code', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.trigger_code (
        trigger_code_id NVARCHAR(200) NOT NULL,
        body NVARCHAR(MAX) NOT NULL,
        CONSTRAINT PK_airc_trigger_code PRIMARY KEY (trigger_code_id)
    );
END;
GO

IF OBJECT_ID(N'dbo.exec', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.[exec] (
        installation_url NVARCHAR(500) NOT NULL,
        snapshot_at DATETIME2(3) NOT NULL,
        taken_by NVARCHAR(80) NOT NULL,
        send_id NVARCHAR(40) NOT NULL,
        [exec] INT NOT NULL,
        ename NVARCHAR(80) NOT NULL,
        [type] NCHAR(1) NOT NULL,
        title NVARCHAR(256) NOT NULL,
        CONSTRAINT PK_airc_exec PRIMARY KEY (installation_url, snapshot_at, [exec]),
        CONSTRAINT FK_airc_exec_installation
            FOREIGN KEY (installation_url) REFERENCES dbo.installation (url)
,
        CONSTRAINT FK_airc_exec_send
            FOREIGN KEY (send_id) REFERENCES dbo.send (send_id)
    );
    CREATE INDEX IX_airc_exec_send ON dbo.[exec] (send_id);
END;
GO

IF OBJECT_ID(N'dbo.formlinks', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.formlinks (
        installation_url NVARCHAR(500) NOT NULL,
        snapshot_at DATETIME2(3) NOT NULL,
        taken_by NVARCHAR(80) NOT NULL,
        send_id NVARCHAR(40) NOT NULL,
        fatform INT NOT NULL,
        sonform INT NOT NULL,
        pos INT NOT NULL,
        CONSTRAINT PK_airc_formlinks PRIMARY KEY (installation_url, snapshot_at, fatform, sonform),
        CONSTRAINT FK_airc_formlinks_installation
            FOREIGN KEY (installation_url) REFERENCES dbo.installation (url),
        CONSTRAINT FK_airc_formlinks_fatform
            FOREIGN KEY (installation_url, snapshot_at, fatform)
            REFERENCES dbo.[exec] (installation_url, snapshot_at, [exec]),
        CONSTRAINT FK_airc_formlinks_sonform
            FOREIGN KEY (installation_url, snapshot_at, sonform)
            REFERENCES dbo.[exec] (installation_url, snapshot_at, [exec])
,
        CONSTRAINT FK_airc_formlinks_send
            FOREIGN KEY (send_id) REFERENCES dbo.send (send_id)
    );
    CREATE INDEX IX_airc_formlinks_send ON dbo.formlinks (send_id);
END;
GO

IF OBJECT_ID(N'dbo.formjoins', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.formjoins (
        installation_url NVARCHAR(500) NOT NULL,
        snapshot_at DATETIME2(3) NOT NULL,
        taken_by NVARCHAR(80) NOT NULL,
        send_id NVARCHAR(40) NOT NULL,
        oform INT NOT NULL,
        tform INT NOT NULL,
        tname NVARCHAR(80) NOT NULL,
        oname NVARCHAR(80) NOT NULL,
        tcol NVARCHAR(80) NOT NULL,
        weight INT NOT NULL,
        CONSTRAINT PK_airc_formjoins PRIMARY KEY (installation_url, snapshot_at, oform, tform, tcol),
        CONSTRAINT FK_airc_formjoins_installation
            FOREIGN KEY (installation_url) REFERENCES dbo.installation (url),
        CONSTRAINT FK_airc_formjoins_oform
            FOREIGN KEY (installation_url, snapshot_at, oform)
            REFERENCES dbo.[exec] (installation_url, snapshot_at, [exec])
,
        CONSTRAINT FK_airc_formjoins_send
            FOREIGN KEY (send_id) REFERENCES dbo.send (send_id)
    );
    CREATE INDEX IX_airc_formjoins_send ON dbo.formjoins (send_id);
END;
GO

IF OBJECT_ID(N'dbo.formclmns', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.formclmns (
        installation_url NVARCHAR(500) NOT NULL,
        snapshot_at DATETIME2(3) NOT NULL,
        taken_by NVARCHAR(80) NOT NULL,
        send_id NVARCHAR(40) NOT NULL,
        form INT NOT NULL,
        name NVARCHAR(80) NOT NULL,
        title NVARCHAR(256) NOT NULL,
        [type] NVARCHAR(16) NOT NULL,
        width INT NOT NULL,
        pos INT NULL,
        CONSTRAINT PK_airc_formclmns PRIMARY KEY (installation_url, snapshot_at, form, name),
        CONSTRAINT FK_airc_formclmns_installation
            FOREIGN KEY (installation_url) REFERENCES dbo.installation (url),
        CONSTRAINT FK_airc_formclmns_form
            FOREIGN KEY (installation_url, snapshot_at, form)
            REFERENCES dbo.[exec] (installation_url, snapshot_at, [exec])
,
        CONSTRAINT FK_airc_formclmns_send
            FOREIGN KEY (send_id) REFERENCES dbo.send (send_id)
    );
    CREATE INDEX IX_airc_formclmns_send ON dbo.formclmns (send_id);
END;
GO

IF OBJECT_ID(N'dbo.catalog', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.catalog (
        installation_url NVARCHAR(500) NOT NULL,
        snapshot_at DATETIME2(3) NOT NULL,
        taken_by NVARCHAR(80) NOT NULL,
        send_id NVARCHAR(40) NOT NULL,
        [table] INT NOT NULL,
        tname NVARCHAR(80) NOT NULL,
        size INT NOT NULL,
        CONSTRAINT PK_airc_catalog PRIMARY KEY (installation_url, snapshot_at, [table]),
        CONSTRAINT FK_airc_catalog_installation
            FOREIGN KEY (installation_url) REFERENCES dbo.installation (url)
,
        CONSTRAINT FK_airc_catalog_send
            FOREIGN KEY (send_id) REFERENCES dbo.send (send_id)
    );
    CREATE INDEX IX_airc_catalog_send ON dbo.catalog (send_id);
END;
GO

IF OBJECT_ID(N'dbo.columns', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.[columns] (
        installation_url NVARCHAR(500) NOT NULL,
        snapshot_at DATETIME2(3) NOT NULL,
        taken_by NVARCHAR(80) NOT NULL,
        send_id NVARCHAR(40) NOT NULL,
        [table] INT NOT NULL,
        cname NVARCHAR(80) NOT NULL,
        title NVARCHAR(256) NOT NULL,
        [type] NVARCHAR(16) NOT NULL,
        width INT NOT NULL,
        size INT NOT NULL,
        CONSTRAINT PK_airc_columns PRIMARY KEY (installation_url, snapshot_at, [table], cname),
        CONSTRAINT FK_airc_columns_installation
            FOREIGN KEY (installation_url) REFERENCES dbo.installation (url),
        CONSTRAINT FK_airc_columns_catalog
            FOREIGN KEY (installation_url, snapshot_at, [table])
            REFERENCES dbo.catalog (installation_url, snapshot_at, [table])
,
        CONSTRAINT FK_airc_columns_send
            FOREIGN KEY (send_id) REFERENCES dbo.send (send_id)
    );
    CREATE INDEX IX_airc_columns_send ON dbo.[columns] (send_id);
END;
GO

IF OBJECT_ID(N'dbo.progparam', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.progparam (
        installation_url NVARCHAR(500) NOT NULL,
        snapshot_at DATETIME2(3) NOT NULL,
        taken_by NVARCHAR(80) NOT NULL,
        send_id NVARCHAR(40) NOT NULL,
        prog INT NOT NULL,
        pos INT NOT NULL,
        name NVARCHAR(80) NOT NULL,
        [type] NVARCHAR(16) NOT NULL,
        expr NVARCHAR(MAX) NOT NULL,
        CONSTRAINT PK_airc_progparam PRIMARY KEY (installation_url, snapshot_at, prog, pos),
        CONSTRAINT FK_airc_progparam_installation
            FOREIGN KEY (installation_url) REFERENCES dbo.installation (url),
        CONSTRAINT FK_airc_progparam_prog
            FOREIGN KEY (installation_url, snapshot_at, prog)
            REFERENCES dbo.[exec] (installation_url, snapshot_at, [exec])
,
        CONSTRAINT FK_airc_progparam_send
            FOREIGN KEY (send_id) REFERENCES dbo.send (send_id)
    );
    CREATE INDEX IX_airc_progparam_send ON dbo.progparam (send_id);
END;
GO

IF OBJECT_ID(N'dbo.programs', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.programs (
        installation_url NVARCHAR(500) NOT NULL,
        snapshot_at DATETIME2(3) NOT NULL,
        taken_by NVARCHAR(80) NOT NULL,
        send_id NVARCHAR(40) NOT NULL,
        [exec] INT NOT NULL,
        prog INT NOT NULL,
        pos INT NOT NULL,
        execrun INT NOT NULL,
        CONSTRAINT PK_airc_programs PRIMARY KEY (installation_url, snapshot_at, [exec], pos),
        CONSTRAINT FK_airc_programs_installation
            FOREIGN KEY (installation_url) REFERENCES dbo.installation (url),
        CONSTRAINT FK_airc_programs_exec
            FOREIGN KEY (installation_url, snapshot_at, [exec])
            REFERENCES dbo.[exec] (installation_url, snapshot_at, [exec])
,
        CONSTRAINT FK_airc_programs_send
            FOREIGN KEY (send_id) REFERENCES dbo.send (send_id)
    );
    CREATE INDEX IX_airc_programs_send ON dbo.programs (send_id);
END;
GO

IF OBJECT_ID(N'dbo.programstext', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.programstext (
        installation_url NVARCHAR(500) NOT NULL,
        snapshot_at DATETIME2(3) NOT NULL,
        taken_by NVARCHAR(80) NOT NULL,
        send_id NVARCHAR(40) NOT NULL,
        prog INT NOT NULL,
        textline INT NOT NULL,
        [text] NVARCHAR(MAX) NOT NULL,
        CONSTRAINT PK_airc_programstext PRIMARY KEY (installation_url, snapshot_at, prog, textline),
        CONSTRAINT FK_airc_programstext_installation
            FOREIGN KEY (installation_url) REFERENCES dbo.installation (url)
,
        CONSTRAINT FK_airc_programstext_send
            FOREIGN KEY (send_id) REFERENCES dbo.send (send_id)
    );
    CREATE INDEX IX_airc_programstext_send ON dbo.programstext (send_id);
END;
GO

IF OBJECT_ID(N'dbo.repclmns', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.repclmns (
        installation_url NVARCHAR(500) NOT NULL,
        snapshot_at DATETIME2(3) NOT NULL,
        taken_by NVARCHAR(80) NOT NULL,
        send_id NVARCHAR(40) NOT NULL,
        [exec] INT NOT NULL,
        pos INT NOT NULL,
        CONSTRAINT PK_airc_repclmns PRIMARY KEY (installation_url, snapshot_at, [exec], pos),
        CONSTRAINT FK_airc_repclmns_installation
            FOREIGN KEY (installation_url) REFERENCES dbo.installation (url),
        CONSTRAINT FK_airc_repclmns_exec
            FOREIGN KEY (installation_url, snapshot_at, [exec])
            REFERENCES dbo.[exec] (installation_url, snapshot_at, [exec])
,
        CONSTRAINT FK_airc_repclmns_send
            FOREIGN KEY (send_id) REFERENCES dbo.send (send_id)
    );
    CREATE INDEX IX_airc_repclmns_send ON dbo.repclmns (send_id);
END;
GO

IF OBJECT_ID(N'dbo.repclmnstext', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.repclmnstext (
        installation_url NVARCHAR(500) NOT NULL,
        snapshot_at DATETIME2(3) NOT NULL,
        taken_by NVARCHAR(80) NOT NULL,
        send_id NVARCHAR(40) NOT NULL,
        [exec] INT NOT NULL,
        pos INT NOT NULL,
        textline INT NOT NULL,
        [text] NVARCHAR(MAX) NOT NULL,
        CONSTRAINT PK_airc_repclmnstext PRIMARY KEY (installation_url, snapshot_at, [exec], pos, textline),
        CONSTRAINT FK_airc_repclmnstext_installation
            FOREIGN KEY (installation_url) REFERENCES dbo.installation (url),
        CONSTRAINT FK_airc_repclmnstext_exec
            FOREIGN KEY (installation_url, snapshot_at, [exec])
            REFERENCES dbo.[exec] (installation_url, snapshot_at, [exec])
,
        CONSTRAINT FK_airc_repclmnstext_send
            FOREIGN KEY (send_id) REFERENCES dbo.send (send_id)
    );
    CREATE INDEX IX_airc_repclmnstext_send ON dbo.repclmnstext (send_id);
END;
GO

IF OBJECT_ID(N'dbo.menu', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.menu (
        installation_url NVARCHAR(500) NOT NULL,
        snapshot_at DATETIME2(3) NOT NULL,
        taken_by NVARCHAR(80) NOT NULL,
        send_id NVARCHAR(40) NOT NULL,
        [exec] INT NOT NULL,
        execrun INT NOT NULL,
        pos INT NOT NULL,
        CONSTRAINT PK_airc_menu PRIMARY KEY (installation_url, snapshot_at, [exec], pos),
        CONSTRAINT FK_airc_menu_installation
            FOREIGN KEY (installation_url) REFERENCES dbo.installation (url),
        CONSTRAINT FK_airc_menu_exec
            FOREIGN KEY (installation_url, snapshot_at, [exec])
            REFERENCES dbo.[exec] (installation_url, snapshot_at, [exec])
,
        CONSTRAINT FK_airc_menu_send
            FOREIGN KEY (send_id) REFERENCES dbo.send (send_id)
    );
    CREATE INDEX IX_airc_menu_send ON dbo.menu (send_id);
END;
GO

IF OBJECT_ID(N'dbo.triggers', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.triggers (
        installation_url NVARCHAR(500) NOT NULL,
        snapshot_at DATETIME2(3) NOT NULL,
        taken_by NVARCHAR(80) NOT NULL,
        send_id NVARCHAR(40) NOT NULL,
        trig INT NOT NULL,
        trigname NVARCHAR(80) NOT NULL,
        CONSTRAINT PK_airc_triggers PRIMARY KEY (installation_url, snapshot_at, trig),
        CONSTRAINT FK_airc_triggers_installation
            FOREIGN KEY (installation_url) REFERENCES dbo.installation (url)
,
        CONSTRAINT FK_airc_triggers_send
            FOREIGN KEY (send_id) REFERENCES dbo.send (send_id)
    );
    CREATE INDEX IX_airc_triggers_send ON dbo.triggers (send_id);
END;
GO

IF OBJECT_ID(N'dbo.formtrigtext', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.formtrigtext (
        installation_url NVARCHAR(500) NOT NULL,
        snapshot_at DATETIME2(3) NOT NULL,
        taken_by NVARCHAR(80) NOT NULL,
        send_id NVARCHAR(40) NOT NULL,
        form INT NOT NULL,
        trig INT NOT NULL,
        textline INT NOT NULL,
        incform INT NOT NULL,
        trigger_code_id NVARCHAR(200) NOT NULL,
        CONSTRAINT PK_airc_formtrigtext PRIMARY KEY (installation_url, snapshot_at, form, trig, textline),
        CONSTRAINT FK_airc_formtrigtext_installation
            FOREIGN KEY (installation_url) REFERENCES dbo.installation (url),
        CONSTRAINT FK_airc_formtrigtext_form
            FOREIGN KEY (installation_url, snapshot_at, form)
            REFERENCES dbo.[exec] (installation_url, snapshot_at, [exec]),
        CONSTRAINT FK_airc_formtrigtext_send
            FOREIGN KEY (send_id) REFERENCES dbo.send (send_id)
    );
    CREATE INDEX IX_airc_formtrigtext_send ON dbo.formtrigtext (send_id);
END;
GO

IF OBJECT_ID(N'dbo.formcltrigtext', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.formcltrigtext (
        installation_url NVARCHAR(500) NOT NULL,
        snapshot_at DATETIME2(3) NOT NULL,
        taken_by NVARCHAR(80) NOT NULL,
        send_id NVARCHAR(40) NOT NULL,
        form INT NOT NULL,
        name NVARCHAR(80) NOT NULL,
        trig INT NOT NULL,
        textline INT NOT NULL,
        incform INT NOT NULL,
        trigger_code_id NVARCHAR(200) NOT NULL,
        CONSTRAINT PK_airc_formcltrigtext PRIMARY KEY (installation_url, snapshot_at, form, name, trig, textline),
        CONSTRAINT FK_airc_formcltrigtext_installation
            FOREIGN KEY (installation_url) REFERENCES dbo.installation (url),
        CONSTRAINT FK_airc_formcltrigtext_form
            FOREIGN KEY (installation_url, snapshot_at, form)
            REFERENCES dbo.[exec] (installation_url, snapshot_at, [exec]),
        CONSTRAINT FK_airc_formcltrigtext_send
            FOREIGN KEY (send_id) REFERENCES dbo.send (send_id)
    );
    CREATE INDEX IX_airc_formcltrigtext_send ON dbo.formcltrigtext (send_id);
END;
GO

-- Add send_id when this script is re-run against tables created earlier.

IF COL_LENGTH(N'dbo.exec', N'send_id') IS NULL
BEGIN
    ALTER TABLE dbo.[exec] ADD send_id NVARCHAR(40) NULL;
    ALTER TABLE dbo.[exec] ADD CONSTRAINT FK_airc_exec_send
        FOREIGN KEY (send_id) REFERENCES dbo.send (send_id);
    CREATE INDEX IX_airc_exec_send ON dbo.[exec] (send_id);
END;
GO

IF COL_LENGTH(N'dbo.formlinks', N'send_id') IS NULL
BEGIN
    ALTER TABLE dbo.formlinks ADD send_id NVARCHAR(40) NULL;
    ALTER TABLE dbo.formlinks ADD CONSTRAINT FK_airc_formlinks_send
        FOREIGN KEY (send_id) REFERENCES dbo.send (send_id);
    CREATE INDEX IX_airc_formlinks_send ON dbo.formlinks (send_id);
END;
GO

IF COL_LENGTH(N'dbo.formjoins', N'send_id') IS NULL
BEGIN
    ALTER TABLE dbo.formjoins ADD send_id NVARCHAR(40) NULL;
    ALTER TABLE dbo.formjoins ADD CONSTRAINT FK_airc_formjoins_send
        FOREIGN KEY (send_id) REFERENCES dbo.send (send_id);
    CREATE INDEX IX_airc_formjoins_send ON dbo.formjoins (send_id);
END;
GO

IF COL_LENGTH(N'dbo.formclmns', N'send_id') IS NULL
BEGIN
    ALTER TABLE dbo.formclmns ADD send_id NVARCHAR(40) NULL;
    ALTER TABLE dbo.formclmns ADD CONSTRAINT FK_airc_formclmns_send
        FOREIGN KEY (send_id) REFERENCES dbo.send (send_id);
    CREATE INDEX IX_airc_formclmns_send ON dbo.formclmns (send_id);
END;
GO

IF COL_LENGTH(N'dbo.catalog', N'send_id') IS NULL
BEGIN
    ALTER TABLE dbo.catalog ADD send_id NVARCHAR(40) NULL;
    ALTER TABLE dbo.catalog ADD CONSTRAINT FK_airc_catalog_send
        FOREIGN KEY (send_id) REFERENCES dbo.send (send_id);
    CREATE INDEX IX_airc_catalog_send ON dbo.catalog (send_id);
END;
GO

IF COL_LENGTH(N'dbo.columns', N'send_id') IS NULL
BEGIN
    ALTER TABLE dbo.[columns] ADD send_id NVARCHAR(40) NULL;
    ALTER TABLE dbo.[columns] ADD CONSTRAINT FK_airc_columns_send
        FOREIGN KEY (send_id) REFERENCES dbo.send (send_id);
    CREATE INDEX IX_airc_columns_send ON dbo.[columns] (send_id);
END;
GO

IF COL_LENGTH(N'dbo.progparam', N'send_id') IS NULL
BEGIN
    ALTER TABLE dbo.progparam ADD send_id NVARCHAR(40) NULL;
    ALTER TABLE dbo.progparam ADD CONSTRAINT FK_airc_progparam_send
        FOREIGN KEY (send_id) REFERENCES dbo.send (send_id);
    CREATE INDEX IX_airc_progparam_send ON dbo.progparam (send_id);
END;
GO

IF COL_LENGTH(N'dbo.programs', N'send_id') IS NULL
BEGIN
    ALTER TABLE dbo.programs ADD send_id NVARCHAR(40) NULL;
    ALTER TABLE dbo.programs ADD CONSTRAINT FK_airc_programs_send
        FOREIGN KEY (send_id) REFERENCES dbo.send (send_id);
    CREATE INDEX IX_airc_programs_send ON dbo.programs (send_id);
END;
GO

IF COL_LENGTH(N'dbo.programstext', N'send_id') IS NULL
BEGIN
    ALTER TABLE dbo.programstext ADD send_id NVARCHAR(40) NULL;
    ALTER TABLE dbo.programstext ADD CONSTRAINT FK_airc_programstext_send
        FOREIGN KEY (send_id) REFERENCES dbo.send (send_id);
    CREATE INDEX IX_airc_programstext_send ON dbo.programstext (send_id);
END;
GO

IF COL_LENGTH(N'dbo.repclmns', N'send_id') IS NULL
BEGIN
    ALTER TABLE dbo.repclmns ADD send_id NVARCHAR(40) NULL;
    ALTER TABLE dbo.repclmns ADD CONSTRAINT FK_airc_repclmns_send
        FOREIGN KEY (send_id) REFERENCES dbo.send (send_id);
    CREATE INDEX IX_airc_repclmns_send ON dbo.repclmns (send_id);
END;
GO

IF COL_LENGTH(N'dbo.repclmnstext', N'send_id') IS NULL
BEGIN
    ALTER TABLE dbo.repclmnstext ADD send_id NVARCHAR(40) NULL;
    ALTER TABLE dbo.repclmnstext ADD CONSTRAINT FK_airc_repclmnstext_send
        FOREIGN KEY (send_id) REFERENCES dbo.send (send_id);
    CREATE INDEX IX_airc_repclmnstext_send ON dbo.repclmnstext (send_id);
END;
GO

IF COL_LENGTH(N'dbo.menu', N'send_id') IS NULL
BEGIN
    ALTER TABLE dbo.menu ADD send_id NVARCHAR(40) NULL;
    ALTER TABLE dbo.menu ADD CONSTRAINT FK_airc_menu_send
        FOREIGN KEY (send_id) REFERENCES dbo.send (send_id);
    CREATE INDEX IX_airc_menu_send ON dbo.menu (send_id);
END;
GO

IF COL_LENGTH(N'dbo.triggers', N'send_id') IS NULL
BEGIN
    ALTER TABLE dbo.triggers ADD send_id NVARCHAR(40) NULL;
    ALTER TABLE dbo.triggers ADD CONSTRAINT FK_airc_triggers_send
        FOREIGN KEY (send_id) REFERENCES dbo.send (send_id);
    CREATE INDEX IX_airc_triggers_send ON dbo.triggers (send_id);
END;
GO

IF COL_LENGTH(N'dbo.formtrigtext', N'send_id') IS NULL
BEGIN
    ALTER TABLE dbo.formtrigtext ADD send_id NVARCHAR(40) NULL;
    ALTER TABLE dbo.formtrigtext ADD CONSTRAINT FK_airc_formtrigtext_send
        FOREIGN KEY (send_id) REFERENCES dbo.send (send_id);
    CREATE INDEX IX_airc_formtrigtext_send ON dbo.formtrigtext (send_id);
END;
GO

IF COL_LENGTH(N'dbo.formcltrigtext', N'send_id') IS NULL
BEGIN
    ALTER TABLE dbo.formcltrigtext ADD send_id NVARCHAR(40) NULL;
    ALTER TABLE dbo.formcltrigtext ADD CONSTRAINT FK_airc_formcltrigtext_send
        FOREIGN KEY (send_id) REFERENCES dbo.send (send_id);
    CREATE INDEX IX_airc_formcltrigtext_send ON dbo.formcltrigtext (send_id);
END;
GO

/* form-column-trig-line ids are longer than 64. A truncated insert was
   escaping the webhook and IIS answered 502. */
IF COL_LENGTH(N'dbo.trigger_code', N'trigger_code_id') < 400
BEGIN
    IF OBJECT_ID(N'FK_airc_formtrigtext_code', N'F') IS NOT NULL
        ALTER TABLE dbo.formtrigtext DROP CONSTRAINT FK_airc_formtrigtext_code;
    IF OBJECT_ID(N'FK_airc_formcltrigtext_code', N'F') IS NOT NULL
        ALTER TABLE dbo.formcltrigtext DROP CONSTRAINT FK_airc_formcltrigtext_code;
    ALTER TABLE dbo.trigger_code DROP CONSTRAINT PK_airc_trigger_code;
    ALTER TABLE dbo.trigger_code ALTER COLUMN trigger_code_id NVARCHAR(200) NOT NULL;
    ALTER TABLE dbo.formtrigtext ALTER COLUMN trigger_code_id NVARCHAR(200) NOT NULL;
    ALTER TABLE dbo.formcltrigtext ALTER COLUMN trigger_code_id NVARCHAR(200) NOT NULL;
    ALTER TABLE dbo.trigger_code ADD CONSTRAINT PK_airc_trigger_code PRIMARY KEY (trigger_code_id);
END;
GO

IF OBJECT_ID(N'FK_airc_formtrigtext_code', N'F') IS NOT NULL
    ALTER TABLE dbo.formtrigtext DROP CONSTRAINT FK_airc_formtrigtext_code;
IF OBJECT_ID(N'FK_airc_formcltrigtext_code', N'F') IS NOT NULL
    ALTER TABLE dbo.formcltrigtext DROP CONSTRAINT FK_airc_formcltrigtext_code;
GO
