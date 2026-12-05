-- gitjobs schema 17: intake rows linked to gitjobs.Repo.

IF OBJECT_ID(N'gitjobs.Intake', N'U') IS NULL
BEGIN
    CREATE TABLE gitjobs.Intake (
        IntakeId NVARCHAR(64) NOT NULL
            CONSTRAINT PK_gitjobs_Intake PRIMARY KEY,
        Kind NVARCHAR(32) NOT NULL,
        RepoId INT NOT NULL,
        Title NVARCHAR(400) NOT NULL
            CONSTRAINT DF_gitjobs_Intake_Title DEFAULT (N''),
        Body NVARCHAR(MAX) NOT NULL
            CONSTRAINT DF_gitjobs_Intake_Body DEFAULT (N''),
        TitleKey NVARCHAR(400) NOT NULL
            CONSTRAINT DF_gitjobs_Intake_TitleKey DEFAULT (N''),
        IssueNumber INT NULL,
        Url NVARCHAR(500) NULL,
        State NVARCHAR(64) NOT NULL
            CONSTRAINT DF_gitjobs_Intake_State DEFAULT (N''),
        CreatedAtUtc DATETIME2 NOT NULL
            CONSTRAINT DF_gitjobs_Intake_Created DEFAULT (SYSUTCDATETIME()),
        PayloadJson NVARCHAR(MAX) NOT NULL
            CONSTRAINT DF_gitjobs_Intake_Payload DEFAULT (N'{}'),
        CONSTRAINT FK_gitjobs_Intake_Repo
            FOREIGN KEY (RepoId) REFERENCES gitjobs.Repo (RepoId)
    );
END;

IF NOT EXISTS (
    SELECT 1 FROM sys.indexes
    WHERE name = N'IX_gitjobs_Intake_RepoTitle'
      AND object_id = OBJECT_ID(N'gitjobs.Intake')
)
    CREATE INDEX IX_gitjobs_Intake_RepoTitle
        ON gitjobs.Intake (RepoId, TitleKey)
        WHERE IssueNumber IS NOT NULL;

IF NOT EXISTS (SELECT 1 FROM gitjobs.SchemaVersion WHERE Version = 17)
    INSERT INTO gitjobs.SchemaVersion (Version, AppliedAtUtc)
    VALUES (17, SYSUTCDATETIME());
