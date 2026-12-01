-- gitjobs: Depends-on edges and focus priority (idempotent).
SET NOCOUNT ON;
SET XACT_ABORT ON;
GO

IF COL_LENGTH(N'gitjobs.Job', N'DependsJson') IS NULL
    ALTER TABLE gitjobs.Job ADD DependsJson NVARCHAR(MAX) NULL;
GO

IF COL_LENGTH(N'gitjobs.Job', N'FocusPriority') IS NULL
    ALTER TABLE gitjobs.Job ADD FocusPriority INT NULL;
GO

IF OBJECT_ID(N'gitjobs.JobDepend', N'U') IS NULL
BEGIN
    CREATE TABLE gitjobs.JobDepend (
        Bucket NVARCHAR(16) NOT NULL,
        Repo NVARCHAR(256) NOT NULL,
        Task NVARCHAR(16) NOT NULL,
        IssueId NVARCHAR(32) NOT NULL,
        DependsRepo NVARCHAR(256) NOT NULL,
        DependsNumber INT NOT NULL,
        CONSTRAINT PK_gitjobs_JobDepend PRIMARY KEY (
            Bucket, Repo, Task, IssueId, DependsRepo, DependsNumber
        )
    );
END;
GO

IF NOT EXISTS (
    SELECT 1 FROM sys.indexes
    WHERE name = N'IX_gitjobs_JobDepend_Target'
      AND object_id = OBJECT_ID(N'gitjobs.JobDepend')
)
BEGIN
    CREATE INDEX IX_gitjobs_JobDepend_Target
        ON gitjobs.JobDepend (DependsRepo, DependsNumber);
END;
GO

IF NOT EXISTS (SELECT 1 FROM gitjobs.SchemaVersion WHERE Version = 2)
    INSERT INTO gitjobs.SchemaVersion (Version) VALUES (2);
GO
