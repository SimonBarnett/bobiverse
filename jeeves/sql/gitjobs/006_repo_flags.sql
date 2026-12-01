-- gitjobs schema 6: flags on a repo. priority-customer implies low focus
-- when the repo has no stronger focus (priority is null or worse than 9).

IF OBJECT_ID(N'gitjobs.RepoFlag', N'U') IS NULL
BEGIN
    CREATE TABLE gitjobs.RepoFlag (
        RepoId INT NOT NULL,
        Flag NVARCHAR(64) NOT NULL,
        CONSTRAINT PK_gitjobs_RepoFlag PRIMARY KEY (RepoId, Flag),
        CONSTRAINT FK_gitjobs_RepoFlag_Repo
            FOREIGN KEY (RepoId) REFERENCES gitjobs.Repo (RepoId)
    );
    CREATE INDEX IX_gitjobs_RepoFlag_Flag ON gitjobs.RepoFlag (Flag);
END;

IF NOT EXISTS (SELECT 1 FROM gitjobs.SchemaVersion WHERE Version = 6)
    INSERT INTO gitjobs.SchemaVersion (Version, AppliedAtUtc)
    VALUES (6, SYSUTCDATETIME());
