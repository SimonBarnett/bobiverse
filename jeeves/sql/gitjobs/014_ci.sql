-- gitjobs schema 14: CI runs from workflow_run and check_run on POST /bob/v1/git.

IF OBJECT_ID(N'gitjobs.Ci', N'U') IS NULL
BEGIN
    CREATE TABLE gitjobs.Ci (
        CiId INT IDENTITY(1, 1) NOT NULL
            CONSTRAINT PK_gitjobs_Ci PRIMARY KEY,
        RepoId INT NOT NULL,
        Source NVARCHAR(32) NOT NULL,
        ExternalId NVARCHAR(64) NOT NULL,
        Name NVARCHAR(200) NOT NULL
            CONSTRAINT DF_gitjobs_Ci_Name DEFAULT (N''),
        Status NVARCHAR(32) NOT NULL
            CONSTRAINT DF_gitjobs_Ci_Status DEFAULT (N''),
        Conclusion NVARCHAR(32) NOT NULL
            CONSTRAINT DF_gitjobs_Ci_Conclusion DEFAULT (N''),
        HeadSha NVARCHAR(64) NOT NULL
            CONSTRAINT DF_gitjobs_Ci_HeadSha DEFAULT (N''),
        HtmlUrl NVARCHAR(400) NOT NULL
            CONSTRAINT DF_gitjobs_Ci_HtmlUrl DEFAULT (N''),
        UpdatedAtUtc DATETIME2 NOT NULL
            CONSTRAINT DF_gitjobs_Ci_Updated DEFAULT (SYSUTCDATETIME()),
        CONSTRAINT UQ_gitjobs_Ci UNIQUE (RepoId, Source, ExternalId),
        CONSTRAINT FK_gitjobs_Ci_Repo
            FOREIGN KEY (RepoId) REFERENCES gitjobs.Repo (RepoId)
    );
    CREATE INDEX IX_gitjobs_Ci_Repo ON gitjobs.Ci (RepoId, UpdatedAtUtc);
END;

IF NOT EXISTS (SELECT 1 FROM gitjobs.SchemaVersion WHERE Version = 14)
    INSERT INTO gitjobs.SchemaVersion (Version, AppliedAtUtc)
    VALUES (14, SYSUTCDATETIME());
