-- gitjobs schema 18: agent weights live in gitjobs.AgentModel.
-- Webhook install must not drop this table. 012 creates it; this file
-- creates it again on databases that never applied 012.

IF OBJECT_ID(N'gitjobs.AgentModel', N'U') IS NULL
BEGIN
    CREATE TABLE gitjobs.AgentModel (
        Agent NVARCHAR(64) NOT NULL
            CONSTRAINT PK_gitjobs_AgentModel PRIMARY KEY,
        Cli NVARCHAR(64) NOT NULL,
        ModelName NVARCHAR(200) NOT NULL,
        ContextText NVARCHAR(32) NOT NULL
            CONSTRAINT DF_gitjobs_AgentModel_Context_18 DEFAULT (N''),
        Effort NVARCHAR(32) NOT NULL
            CONSTRAINT DF_gitjobs_AgentModel_Effort_18 DEFAULT (N''),
        SortOrder INT NOT NULL
            CONSTRAINT DF_gitjobs_AgentModel_Sort_18 DEFAULT (0)
    );
END;

IF NOT EXISTS (SELECT 1 FROM gitjobs.SchemaVersion WHERE Version = 18)
    INSERT INTO gitjobs.SchemaVersion (Version, AppliedAtUtc)
    VALUES (18, SYSUTCDATETIME());
