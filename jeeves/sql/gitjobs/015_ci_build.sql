-- gitjobs schema 15: link a CI row to the catalog build it runs.

IF COL_LENGTH(N'gitjobs.Ci', N'WorkflowPath') IS NULL
    ALTER TABLE gitjobs.Ci ADD WorkflowPath NVARCHAR(400) NOT NULL
        CONSTRAINT DF_gitjobs_Ci_Path DEFAULT (N'');

IF COL_LENGTH(N'gitjobs.Ci', N'BuildId') IS NULL
    ALTER TABLE gitjobs.Ci ADD BuildId INT NULL;

IF NOT EXISTS (
    SELECT 1 FROM sys.foreign_keys WHERE name = N'FK_gitjobs_Ci_Build'
)
    ALTER TABLE gitjobs.Ci ADD CONSTRAINT FK_gitjobs_Ci_Build
        FOREIGN KEY (BuildId) REFERENCES gitjobs.Build (BuildId);

IF NOT EXISTS (
    SELECT 1 FROM sys.indexes
    WHERE name = N'IX_gitjobs_Ci_Build' AND object_id = OBJECT_ID(N'gitjobs.Ci')
)
    CREATE INDEX IX_gitjobs_Ci_Build ON gitjobs.Ci (BuildId, UpdatedAtUtc);

IF NOT EXISTS (SELECT 1 FROM gitjobs.SchemaVersion WHERE Version = 15)
    INSERT INTO gitjobs.SchemaVersion (Version, AppliedAtUtc)
    VALUES (15, SYSUTCDATETIME());
