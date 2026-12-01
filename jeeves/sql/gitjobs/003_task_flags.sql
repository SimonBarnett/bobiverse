-- gitjobs: task flags (idempotent).
SET NOCOUNT ON;
SET XACT_ABORT ON;
GO

IF COL_LENGTH(N'gitjobs.Job', N'TaskFlags') IS NULL
    ALTER TABLE gitjobs.Job ADD TaskFlags NVARCHAR(MAX) NULL;
GO

IF OBJECT_ID(N'gitjobs.JobFlag', N'U') IS NULL
BEGIN
    CREATE TABLE gitjobs.JobFlag (
        Bucket NVARCHAR(16) NOT NULL,
        Repo NVARCHAR(256) NOT NULL,
        Task NVARCHAR(16) NOT NULL,
        IssueId NVARCHAR(32) NOT NULL,
        Flag NVARCHAR(64) NOT NULL,
        CONSTRAINT PK_gitjobs_JobFlag PRIMARY KEY (
            Bucket, Repo, Task, IssueId, Flag
        )
    );
END;
GO

IF NOT EXISTS (
    SELECT 1 FROM sys.indexes
    WHERE name = N'IX_gitjobs_JobFlag_Flag'
      AND object_id = OBJECT_ID(N'gitjobs.JobFlag')
)
BEGIN
    CREATE INDEX IX_gitjobs_JobFlag_Flag
        ON gitjobs.JobFlag (Flag);
END;
GO

IF NOT EXISTS (SELECT 1 FROM gitjobs.SchemaVersion WHERE Version = 3)
    INSERT INTO gitjobs.SchemaVersion (Version) VALUES (3);
GO
