-- gitjobs MSSQL schema (FR #10993 / theme Jeeves SQL gitjobs).
-- Apply on walrus; fleet connection details: jeeves/docs/gitjobs-connection.md
SET NOCOUNT ON;
SET XACT_ABORT ON;
GO

IF NOT EXISTS (SELECT 1 FROM sys.schemas WHERE name = N'gitjobs')
    EXEC(N'CREATE SCHEMA [gitjobs]');
GO

IF OBJECT_ID(N'gitjobs.SchemaVersion', N'U') IS NULL
BEGIN
    CREATE TABLE gitjobs.SchemaVersion (
        Version INT NOT NULL,
        AppliedAtUtc DATETIME2(3) NOT NULL
            CONSTRAINT DF_gitjobs_SchemaVersion_AppliedAtUtc DEFAULT (SYSUTCDATETIME()),
        CONSTRAINT PK_gitjobs_SchemaVersion PRIMARY KEY (Version)
    );
END;
GO

IF OBJECT_ID(N'gitjobs.Job', N'U') IS NULL
BEGIN
    CREATE TABLE gitjobs.Job (
        JobId BIGINT IDENTITY(1,1) NOT NULL,
        Bucket NVARCHAR(16) NOT NULL,
        Repo NVARCHAR(256) NOT NULL,
        Task NVARCHAR(16) NOT NULL,
        IssueId NVARCHAR(32) NOT NULL,
        Seq INT NULL,
        Url NVARCHAR(2048) NULL,
        Title NVARCHAR(512) NULL,
        RowState NVARCHAR(32) NULL,
        PayloadJson NVARCHAR(MAX) NULL,
        CreatedAtUtc DATETIME2(3) NOT NULL
            CONSTRAINT DF_gitjobs_Job_CreatedAtUtc DEFAULT (SYSUTCDATETIME()),
        UpdatedAtUtc DATETIME2(3) NOT NULL
            CONSTRAINT DF_gitjobs_Job_UpdatedAtUtc DEFAULT (SYSUTCDATETIME()),
        CONSTRAINT PK_gitjobs_Job PRIMARY KEY (JobId),
        CONSTRAINT CK_gitjobs_Job_Bucket CHECK (
            Bucket IN (N'unaccepted', N'accepted', N'done')
        )
    );
END;
GO

IF NOT EXISTS (
    SELECT 1 FROM sys.indexes
    WHERE name = N'UX_gitjobs_Job_BucketRepoTaskIssue'
      AND object_id = OBJECT_ID(N'gitjobs.Job')
)
BEGIN
    CREATE UNIQUE INDEX UX_gitjobs_Job_BucketRepoTaskIssue
        ON gitjobs.Job (Bucket, Repo, Task, IssueId);
END;
GO

IF NOT EXISTS (
    SELECT 1 FROM gitjobs.SchemaVersion WHERE Version = 1
)
BEGIN
    INSERT INTO gitjobs.SchemaVersion (Version, AppliedAtUtc)
    VALUES (1, SYSUTCDATETIME());
END;
GO