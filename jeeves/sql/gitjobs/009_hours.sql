-- gitjobs schema 9: /bob/v1/hours rows, linked to a customer and a task.

IF OBJECT_ID(N'gitjobs.Hours', N'U') IS NULL
BEGIN
    CREATE TABLE gitjobs.Hours (
        HoursId NVARCHAR(40) NOT NULL
            CONSTRAINT PK_gitjobs_Hours PRIMARY KEY,
        IdempotencyKey NVARCHAR(128) NOT NULL,
        CustomerId INT NULL,
        TaskCustomerId INT NULL,
        TaskKind NVARCHAR(8) NULL,
        TaskPath NVARCHAR(400) NULL,
        Agent NVARCHAR(128) NOT NULL,
        Status NVARCHAR(32) NOT NULL,
        StartUtc NVARCHAR(40) NOT NULL,
        EndUtc NVARCHAR(40) NULL,
        DurationMinutes INT NULL,
        PayloadJson NVARCHAR(MAX) NOT NULL,
        UpdatedAtUtc DATETIME2 NOT NULL
            CONSTRAINT DF_gitjobs_Hours_Updated DEFAULT (SYSUTCDATETIME()),
        CONSTRAINT UQ_gitjobs_Hours_Idem UNIQUE (IdempotencyKey),
        CONSTRAINT FK_gitjobs_Hours_Customer
            FOREIGN KEY (CustomerId) REFERENCES gitjobs.Customer (CustomerId),
        CONSTRAINT FK_gitjobs_Hours_Task
            FOREIGN KEY (TaskCustomerId, TaskKind, TaskPath)
            REFERENCES gitjobs.CustomerTask (CustomerId, Kind, Path)
    );
    CREATE INDEX IX_gitjobs_Hours_Customer ON gitjobs.Hours (CustomerId);
    CREATE INDEX IX_gitjobs_Hours_Task ON gitjobs.Hours (TaskCustomerId, TaskKind, TaskPath);
END;

IF NOT EXISTS (SELECT 1 FROM gitjobs.SchemaVersion WHERE Version = 9)
    INSERT INTO gitjobs.SchemaVersion (Version, AppliedAtUtc)
    VALUES (9, SYSUTCDATETIME());
