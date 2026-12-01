-- gitjobs schema 13: Jira webhook tickets for GET/POST /bob/v1/jira.

IF OBJECT_ID(N'gitjobs.JiraTicket', N'U') IS NULL
BEGIN
    CREATE TABLE gitjobs.JiraTicket (
        TicketKey NVARCHAR(128) NOT NULL
            CONSTRAINT PK_gitjobs_JiraTicket PRIMARY KEY,
        Summary NVARCHAR(500) NOT NULL
            CONSTRAINT DF_gitjobs_JiraTicket_Summary DEFAULT (N''),
        StatusName NVARCHAR(120) NOT NULL
            CONSTRAINT DF_gitjobs_JiraTicket_Status DEFAULT (N''),
        Assignee NVARCHAR(200) NOT NULL
            CONSTRAINT DF_gitjobs_JiraTicket_Assignee DEFAULT (N''),
        ProjectKey NVARCHAR(64) NOT NULL
            CONSTRAINT DF_gitjobs_JiraTicket_Project DEFAULT (N''),
        WebhookEvent NVARCHAR(80) NOT NULL
            CONSTRAINT DF_gitjobs_JiraTicket_Event DEFAULT (N''),
        CustomerId INT NULL,
        PayloadJson NVARCHAR(MAX) NOT NULL,
        UpdatedAtUtc NVARCHAR(40) NOT NULL,
        CONSTRAINT FK_gitjobs_JiraTicket_Customer
            FOREIGN KEY (CustomerId) REFERENCES gitjobs.Customer (CustomerId)
    );
END;

IF NOT EXISTS (SELECT 1 FROM gitjobs.SchemaVersion WHERE Version = 13)
    INSERT INTO gitjobs.SchemaVersion (Version, AppliedAtUtc)
    VALUES (13, SYSUTCDATETIME());
