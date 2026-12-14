-- Airc snapshot tables for the walrus \bob git database (MSSQL).
-- Same server and database as gitjobs. Schema airc keeps these names off dbo
-- and off the reserved word EXEC.
-- Apply on walrus. Safe to re-run: each table is created only when missing.
--
-- trigger_code is the one table without installation_url. The body is stored
-- once, keyed by a hash, and shared by every form that posts that same id.
-- Every other table is per installation_url and per snapshot_at.
SET NOCOUNT ON;
SET XACT_ABORT ON;
GO

IF NOT EXISTS (SELECT 1 FROM sys.schemas WHERE name = N'airc')
    EXEC(N'CREATE SCHEMA [airc]');
GO

IF OBJECT_ID(N'airc.installation', N'U') IS NULL
BEGIN
    CREATE TABLE airc.installation (
        url NVARCHAR(500) NOT NULL,
        CONSTRAINT PK_airc_installation PRIMARY KEY (url)
    );
END;
GO

IF OBJECT_ID(N'airc.trigger_code', N'U') IS NULL
BEGIN
    CREATE TABLE airc.trigger_code (
        trigger_code_id NVARCHAR(64) NOT NULL,
        body NVARCHAR(MAX) NOT NULL,
        CONSTRAINT PK_airc_trigger_code PRIMARY KEY (trigger_code_id)
    );
END;
GO

IF OBJECT_ID(N'airc.exec', N'U') IS NULL
BEGIN
    CREATE TABLE airc.[exec] (
        installation_url NVARCHAR(500) NOT NULL,
        snapshot_at DATETIME2(3) NOT NULL,
        taken_by NVARCHAR(80) NOT NULL,
        [exec] INT NOT NULL,
        ename NVARCHAR(80) NOT NULL,
        [type] NCHAR(1) NOT NULL,
        title NVARCHAR(256) NOT NULL,
        CONSTRAINT PK_airc_exec PRIMARY KEY (installation_url, snapshot_at, [exec]),
        CONSTRAINT FK_airc_exec_installation
            FOREIGN KEY (installation_url) REFERENCES airc.installation (url)
    );
END;
GO

IF OBJECT_ID(N'airc.formlinks', N'U') IS NULL
BEGIN
    CREATE TABLE airc.formlinks (
        installation_url NVARCHAR(500) NOT NULL,
        snapshot_at DATETIME2(3) NOT NULL,
        taken_by NVARCHAR(80) NOT NULL,
        fatform INT NOT NULL,
        sonform INT NOT NULL,
        pos INT NOT NULL,
        CONSTRAINT PK_airc_formlinks PRIMARY KEY (installation_url, snapshot_at, fatform, sonform),
        CONSTRAINT FK_airc_formlinks_installation
            FOREIGN KEY (installation_url) REFERENCES airc.installation (url),
        CONSTRAINT FK_airc_formlinks_fatform
            FOREIGN KEY (installation_url, snapshot_at, fatform)
            REFERENCES airc.[exec] (installation_url, snapshot_at, [exec]),
        CONSTRAINT FK_airc_formlinks_sonform
            FOREIGN KEY (installation_url, snapshot_at, sonform)
            REFERENCES airc.[exec] (installation_url, snapshot_at, [exec])
    );
END;
GO

IF OBJECT_ID(N'airc.formjoins', N'U') IS NULL
BEGIN
    CREATE TABLE airc.formjoins (
        installation_url NVARCHAR(500) NOT NULL,
        snapshot_at DATETIME2(3) NOT NULL,
        taken_by NVARCHAR(80) NOT NULL,
        oform INT NOT NULL,
        tform INT NOT NULL,
        tname NVARCHAR(80) NOT NULL,
        oname NVARCHAR(80) NOT NULL,
        tcol NVARCHAR(80) NOT NULL,
        weight INT NOT NULL,
        CONSTRAINT PK_airc_formjoins PRIMARY KEY (installation_url, snapshot_at, oform, tform, tcol),
        CONSTRAINT FK_airc_formjoins_installation
            FOREIGN KEY (installation_url) REFERENCES airc.installation (url),
        CONSTRAINT FK_airc_formjoins_oform
            FOREIGN KEY (installation_url, snapshot_at, oform)
            REFERENCES airc.[exec] (installation_url, snapshot_at, [exec])
    );
END;
GO

IF OBJECT_ID(N'airc.formclmns', N'U') IS NULL
BEGIN
    CREATE TABLE airc.formclmns (
        installation_url NVARCHAR(500) NOT NULL,
        snapshot_at DATETIME2(3) NOT NULL,
        taken_by NVARCHAR(80) NOT NULL,
        form INT NOT NULL,
        name NVARCHAR(80) NOT NULL,
        title NVARCHAR(256) NOT NULL,
        [type] NVARCHAR(16) NOT NULL,
        width INT NOT NULL,
        pos INT NULL,
        CONSTRAINT PK_airc_formclmns PRIMARY KEY (installation_url, snapshot_at, form, name),
        CONSTRAINT FK_airc_formclmns_installation
            FOREIGN KEY (installation_url) REFERENCES airc.installation (url),
        CONSTRAINT FK_airc_formclmns_form
            FOREIGN KEY (installation_url, snapshot_at, form)
            REFERENCES airc.[exec] (installation_url, snapshot_at, [exec])
    );
END;
GO

IF OBJECT_ID(N'airc.catalog', N'U') IS NULL
BEGIN
    CREATE TABLE airc.catalog (
        installation_url NVARCHAR(500) NOT NULL,
        snapshot_at DATETIME2(3) NOT NULL,
        taken_by NVARCHAR(80) NOT NULL,
        [table] INT NOT NULL,
        tname NVARCHAR(80) NOT NULL,
        size INT NOT NULL,
        CONSTRAINT PK_airc_catalog PRIMARY KEY (installation_url, snapshot_at, [table]),
        CONSTRAINT FK_airc_catalog_installation
            FOREIGN KEY (installation_url) REFERENCES airc.installation (url)
    );
END;
GO

IF OBJECT_ID(N'airc.columns', N'U') IS NULL
BEGIN
    CREATE TABLE airc.[columns] (
        installation_url NVARCHAR(500) NOT NULL,
        snapshot_at DATETIME2(3) NOT NULL,
        taken_by NVARCHAR(80) NOT NULL,
        [table] INT NOT NULL,
        cname NVARCHAR(80) NOT NULL,
        title NVARCHAR(256) NOT NULL,
        [type] NVARCHAR(16) NOT NULL,
        width INT NOT NULL,
        size INT NOT NULL,
        CONSTRAINT PK_airc_columns PRIMARY KEY (installation_url, snapshot_at, [table], cname),
        CONSTRAINT FK_airc_columns_installation
            FOREIGN KEY (installation_url) REFERENCES airc.installation (url),
        CONSTRAINT FK_airc_columns_catalog
            FOREIGN KEY (installation_url, snapshot_at, [table])
            REFERENCES airc.catalog (installation_url, snapshot_at, [table])
    );
END;
GO

IF OBJECT_ID(N'airc.progparam', N'U') IS NULL
BEGIN
    CREATE TABLE airc.progparam (
        installation_url NVARCHAR(500) NOT NULL,
        snapshot_at DATETIME2(3) NOT NULL,
        taken_by NVARCHAR(80) NOT NULL,
        prog INT NOT NULL,
        pos INT NOT NULL,
        name NVARCHAR(80) NOT NULL,
        [type] NVARCHAR(16) NOT NULL,
        expr NVARCHAR(MAX) NOT NULL,
        CONSTRAINT PK_airc_progparam PRIMARY KEY (installation_url, snapshot_at, prog, pos),
        CONSTRAINT FK_airc_progparam_installation
            FOREIGN KEY (installation_url) REFERENCES airc.installation (url),
        CONSTRAINT FK_airc_progparam_prog
            FOREIGN KEY (installation_url, snapshot_at, prog)
            REFERENCES airc.[exec] (installation_url, snapshot_at, [exec])
    );
END;
GO

IF OBJECT_ID(N'airc.programs', N'U') IS NULL
BEGIN
    CREATE TABLE airc.programs (
        installation_url NVARCHAR(500) NOT NULL,
        snapshot_at DATETIME2(3) NOT NULL,
        taken_by NVARCHAR(80) NOT NULL,
        [exec] INT NOT NULL,
        prog INT NOT NULL,
        pos INT NOT NULL,
        execrun INT NOT NULL,
        CONSTRAINT PK_airc_programs PRIMARY KEY (installation_url, snapshot_at, [exec], pos),
        CONSTRAINT FK_airc_programs_installation
            FOREIGN KEY (installation_url) REFERENCES airc.installation (url),
        CONSTRAINT FK_airc_programs_exec
            FOREIGN KEY (installation_url, snapshot_at, [exec])
            REFERENCES airc.[exec] (installation_url, snapshot_at, [exec])
    );
END;
GO

IF OBJECT_ID(N'airc.programstext', N'U') IS NULL
BEGIN
    CREATE TABLE airc.programstext (
        installation_url NVARCHAR(500) NOT NULL,
        snapshot_at DATETIME2(3) NOT NULL,
        taken_by NVARCHAR(80) NOT NULL,
        prog INT NOT NULL,
        textline INT NOT NULL,
        [text] NVARCHAR(MAX) NOT NULL,
        CONSTRAINT PK_airc_programstext PRIMARY KEY (installation_url, snapshot_at, prog, textline),
        CONSTRAINT FK_airc_programstext_installation
            FOREIGN KEY (installation_url) REFERENCES airc.installation (url)
    );
END;
GO

IF OBJECT_ID(N'airc.repclmns', N'U') IS NULL
BEGIN
    CREATE TABLE airc.repclmns (
        installation_url NVARCHAR(500) NOT NULL,
        snapshot_at DATETIME2(3) NOT NULL,
        taken_by NVARCHAR(80) NOT NULL,
        [exec] INT NOT NULL,
        pos INT NOT NULL,
        CONSTRAINT PK_airc_repclmns PRIMARY KEY (installation_url, snapshot_at, [exec], pos),
        CONSTRAINT FK_airc_repclmns_installation
            FOREIGN KEY (installation_url) REFERENCES airc.installation (url),
        CONSTRAINT FK_airc_repclmns_exec
            FOREIGN KEY (installation_url, snapshot_at, [exec])
            REFERENCES airc.[exec] (installation_url, snapshot_at, [exec])
    );
END;
GO

IF OBJECT_ID(N'airc.repclmnstext', N'U') IS NULL
BEGIN
    CREATE TABLE airc.repclmnstext (
        installation_url NVARCHAR(500) NOT NULL,
        snapshot_at DATETIME2(3) NOT NULL,
        taken_by NVARCHAR(80) NOT NULL,
        [exec] INT NOT NULL,
        pos INT NOT NULL,
        textline INT NOT NULL,
        [text] NVARCHAR(MAX) NOT NULL,
        CONSTRAINT PK_airc_repclmnstext PRIMARY KEY (installation_url, snapshot_at, [exec], pos, textline),
        CONSTRAINT FK_airc_repclmnstext_installation
            FOREIGN KEY (installation_url) REFERENCES airc.installation (url),
        CONSTRAINT FK_airc_repclmnstext_exec
            FOREIGN KEY (installation_url, snapshot_at, [exec])
            REFERENCES airc.[exec] (installation_url, snapshot_at, [exec])
    );
END;
GO

IF OBJECT_ID(N'airc.menu', N'U') IS NULL
BEGIN
    CREATE TABLE airc.menu (
        installation_url NVARCHAR(500) NOT NULL,
        snapshot_at DATETIME2(3) NOT NULL,
        taken_by NVARCHAR(80) NOT NULL,
        [exec] INT NOT NULL,
        execrun INT NOT NULL,
        pos INT NOT NULL,
        CONSTRAINT PK_airc_menu PRIMARY KEY (installation_url, snapshot_at, [exec], pos),
        CONSTRAINT FK_airc_menu_installation
            FOREIGN KEY (installation_url) REFERENCES airc.installation (url),
        CONSTRAINT FK_airc_menu_exec
            FOREIGN KEY (installation_url, snapshot_at, [exec])
            REFERENCES airc.[exec] (installation_url, snapshot_at, [exec])
    );
END;
GO

IF OBJECT_ID(N'airc.triggers', N'U') IS NULL
BEGIN
    CREATE TABLE airc.triggers (
        installation_url NVARCHAR(500) NOT NULL,
        snapshot_at DATETIME2(3) NOT NULL,
        taken_by NVARCHAR(80) NOT NULL,
        trig INT NOT NULL,
        trigname NVARCHAR(80) NOT NULL,
        CONSTRAINT PK_airc_triggers PRIMARY KEY (installation_url, snapshot_at, trig),
        CONSTRAINT FK_airc_triggers_installation
            FOREIGN KEY (installation_url) REFERENCES airc.installation (url)
    );
END;
GO

IF OBJECT_ID(N'airc.formtrigtext', N'U') IS NULL
BEGIN
    CREATE TABLE airc.formtrigtext (
        installation_url NVARCHAR(500) NOT NULL,
        snapshot_at DATETIME2(3) NOT NULL,
        taken_by NVARCHAR(80) NOT NULL,
        form INT NOT NULL,
        trig INT NOT NULL,
        textline INT NOT NULL,
        incform INT NOT NULL,
        trigger_code_id NVARCHAR(64) NOT NULL,
        CONSTRAINT PK_airc_formtrigtext PRIMARY KEY (installation_url, snapshot_at, form, trig, textline),
        CONSTRAINT FK_airc_formtrigtext_installation
            FOREIGN KEY (installation_url) REFERENCES airc.installation (url),
        CONSTRAINT FK_airc_formtrigtext_form
            FOREIGN KEY (installation_url, snapshot_at, form)
            REFERENCES airc.[exec] (installation_url, snapshot_at, [exec]),
        CONSTRAINT FK_airc_formtrigtext_code
            FOREIGN KEY (trigger_code_id) REFERENCES airc.trigger_code (trigger_code_id)
    );
END;
GO

IF OBJECT_ID(N'airc.formcltrigtext', N'U') IS NULL
BEGIN
    CREATE TABLE airc.formcltrigtext (
        installation_url NVARCHAR(500) NOT NULL,
        snapshot_at DATETIME2(3) NOT NULL,
        taken_by NVARCHAR(80) NOT NULL,
        form INT NOT NULL,
        name NVARCHAR(80) NOT NULL,
        trig INT NOT NULL,
        textline INT NOT NULL,
        incform INT NOT NULL,
        trigger_code_id NVARCHAR(64) NOT NULL,
        CONSTRAINT PK_airc_formcltrigtext PRIMARY KEY (installation_url, snapshot_at, form, name, trig, textline),
        CONSTRAINT FK_airc_formcltrigtext_installation
            FOREIGN KEY (installation_url) REFERENCES airc.installation (url),
        CONSTRAINT FK_airc_formcltrigtext_form
            FOREIGN KEY (installation_url, snapshot_at, form)
            REFERENCES airc.[exec] (installation_url, snapshot_at, [exec]),
        CONSTRAINT FK_airc_formcltrigtext_code
            FOREIGN KEY (trigger_code_id) REFERENCES airc.trigger_code (trigger_code_id)
    );
END;
GO
