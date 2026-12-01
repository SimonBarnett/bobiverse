-- gitjobs schema 12: models catalog (agent weights and CLI model lists).

IF OBJECT_ID(N'gitjobs.AgentModel', N'U') IS NULL
BEGIN
    CREATE TABLE gitjobs.AgentModel (
        Agent NVARCHAR(64) NOT NULL
            CONSTRAINT PK_gitjobs_AgentModel PRIMARY KEY,
        Cli NVARCHAR(64) NOT NULL,
        ModelName NVARCHAR(200) NOT NULL,
        ContextText NVARCHAR(32) NOT NULL
            CONSTRAINT DF_gitjobs_AgentModel_Context DEFAULT (N''),
        Effort NVARCHAR(32) NOT NULL
            CONSTRAINT DF_gitjobs_AgentModel_Effort DEFAULT (N''),
        SortOrder INT NOT NULL
            CONSTRAINT DF_gitjobs_AgentModel_Sort DEFAULT (0)
    );
END;

IF OBJECT_ID(N'gitjobs.CliModel', N'U') IS NULL
BEGIN
    CREATE TABLE gitjobs.CliModel (
        Cli NVARCHAR(32) NOT NULL,
        ModelName NVARCHAR(200) NOT NULL,
        ContextsJson NVARCHAR(MAX) NOT NULL
            CONSTRAINT DF_gitjobs_CliModel_Ctx DEFAULT (N'[]'),
        EffortsJson NVARCHAR(MAX) NOT NULL
            CONSTRAINT DF_gitjobs_CliModel_Eff DEFAULT (N'[]'),
        RefreshedAt NVARCHAR(40) NULL,
        SortOrder INT NOT NULL
            CONSTRAINT DF_gitjobs_CliModel_Sort DEFAULT (0),
        CONSTRAINT PK_gitjobs_CliModel PRIMARY KEY (Cli, ModelName)
    );
END;

IF NOT EXISTS (SELECT 1 FROM gitjobs.SchemaVersion WHERE Version = 12)
    INSERT INTO gitjobs.SchemaVersion (Version, AppliedAtUtc)
    VALUES (12, SYSUTCDATETIME());
