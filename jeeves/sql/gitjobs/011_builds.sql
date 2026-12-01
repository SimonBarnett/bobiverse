-- gitjobs schema 11: !build catalog rows, each linked to gitjobs.Repo.

IF OBJECT_ID(N'gitjobs.Build', N'U') IS NULL
BEGIN
    CREATE TABLE gitjobs.Build (
        BuildId INT IDENTITY(1, 1) NOT NULL
            CONSTRAINT PK_gitjobs_Build PRIMARY KEY,
        RepoId INT NOT NULL,
        Name NVARCHAR(120) NOT NULL,
        Yml NVARCHAR(400) NOT NULL,
        OutputName NVARCHAR(200) NOT NULL,
        InstallTarget NVARCHAR(64) NOT NULL,
        DepJson NVARCHAR(MAX) NOT NULL
            CONSTRAINT DF_gitjobs_Build_Dep DEFAULT (N'[]'),
        VersionText NVARCHAR(32) NOT NULL
            CONSTRAINT DF_gitjobs_Build_Version DEFAULT (N''),
        RefText NVARCHAR(200) NOT NULL
            CONSTRAINT DF_gitjobs_Build_Ref DEFAULT (N''),
        SortOrder INT NOT NULL
            CONSTRAINT DF_gitjobs_Build_Sort DEFAULT (0),
        CONSTRAINT UQ_gitjobs_Build_Name UNIQUE (Name),
        CONSTRAINT FK_gitjobs_Build_Repo
            FOREIGN KEY (RepoId) REFERENCES gitjobs.Repo (RepoId)
    );
    CREATE INDEX IX_gitjobs_Build_Repo ON gitjobs.Build (RepoId, SortOrder);
END;

IF NOT EXISTS (SELECT 1 FROM gitjobs.SchemaVersion WHERE Version = 11)
    INSERT INTO gitjobs.SchemaVersion (Version, AppliedAtUtc)
    VALUES (11, SYSUTCDATETIME());
