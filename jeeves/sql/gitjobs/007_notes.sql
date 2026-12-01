-- gitjobs schema 7: agent comments. A note is on a repo, and may name a job.

IF OBJECT_ID(N'gitjobs.Note', N'U') IS NULL
BEGIN
    CREATE TABLE gitjobs.Note (
        NoteId INT IDENTITY(1, 1) NOT NULL
            CONSTRAINT PK_gitjobs_Note PRIMARY KEY,
        RepoId INT NOT NULL,
        JobId BIGINT NULL,
        Author NVARCHAR(128) NOT NULL,
        Body NVARCHAR(MAX) NOT NULL,
        CreatedAtUtc DATETIME2 NOT NULL
            CONSTRAINT DF_gitjobs_Note_Created DEFAULT (SYSUTCDATETIME()),
        CONSTRAINT FK_gitjobs_Note_Repo
            FOREIGN KEY (RepoId) REFERENCES gitjobs.Repo (RepoId),
        CONSTRAINT FK_gitjobs_Note_Job
            FOREIGN KEY (JobId) REFERENCES gitjobs.Job (JobId)
    );
    CREATE INDEX IX_gitjobs_Note_Repo ON gitjobs.Note (RepoId, CreatedAtUtc);
    CREATE INDEX IX_gitjobs_Note_Job ON gitjobs.Note (JobId, CreatedAtUtc);
END;

IF NOT EXISTS (SELECT 1 FROM gitjobs.SchemaVersion WHERE Version = 7)
    INSERT INTO gitjobs.SchemaVersion (Version, AppliedAtUtc)
    VALUES (7, SYSUTCDATETIME());
