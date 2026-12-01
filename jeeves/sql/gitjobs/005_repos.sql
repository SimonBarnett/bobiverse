-- gitjobs schema 5: one row per repo. Job.RepoId references Repo.RepoId.
-- Focus is a property of the repo (FocusPriority / InFocus), not a job bucket.
-- Idempotent. No secrets.

IF OBJECT_ID(N'gitjobs.Repo', N'U') IS NULL
BEGIN
    CREATE TABLE gitjobs.Repo (
        RepoId INT IDENTITY(1, 1) NOT NULL
            CONSTRAINT PK_gitjobs_Repo PRIMARY KEY,
        Name NVARCHAR(200) NOT NULL,
        FocusPriority INT NULL,
        FocusLabel NVARCHAR(32) NULL,
        InFocus BIT NOT NULL
            CONSTRAINT DF_gitjobs_Repo_InFocus DEFAULT (0),
        FocusStrict BIT NOT NULL
            CONSTRAINT DF_gitjobs_Repo_FocusStrict DEFAULT (0),
        UpdatedAtUtc DATETIME2 NOT NULL
            CONSTRAINT DF_gitjobs_Repo_Updated DEFAULT (SYSUTCDATETIME()),
        CONSTRAINT UQ_gitjobs_Repo_Name UNIQUE (Name)
    );
END;

IF COL_LENGTH(N'gitjobs.Job', N'RepoId') IS NULL
    ALTER TABLE gitjobs.Job ADD RepoId INT NULL;

IF NOT EXISTS (
    SELECT 1 FROM sys.foreign_keys WHERE name = N'FK_gitjobs_Job_Repo'
)
    ALTER TABLE gitjobs.Job
        ADD CONSTRAINT FK_gitjobs_Job_Repo
        FOREIGN KEY (RepoId) REFERENCES gitjobs.Repo (RepoId);

IF NOT EXISTS (SELECT 1 FROM gitjobs.SchemaVersion WHERE Version = 5)
    INSERT INTO gitjobs.SchemaVersion (Version, AppliedAtUtc)
    VALUES (5, SYSUTCDATETIME());
