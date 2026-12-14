// FR #8715 / BOB-12: Weights grid UI (Agent / CLI / Model / Context / Effort).
// FR #8714 / BOB-13: load/save via GET/PUT /bob/v1/models only (no local store).
// FR #8716 / BOB-14: Model/Context/Effort dropdowns from webhook `clis` catalog per CLI.
// FR #9053 / BOB-WEIGHTS-NO-VALIDATE: no Validate button; form dropdowns only (no validate POST).
// FR #9266 / BOB-TRAY-UI-06: Refresh models — local CLI discover → POST refresh → GET rebind.
using System;
using System.Collections.Generic;
using System.Drawing;
using System.Text;
using System.Threading;
using System.Windows.Forms;

namespace BobDialogs
{
    internal class WeightsForm : Form
    {
        // Shared with --dump-weights-columns (exact order is BOB-12 S1 acceptance).
        public static readonly string[] McpIds = new string[] {
            "plan-mcp", "priority-mcp", "bob-mcp", "jeeves-mcp", "ask-mcp", "hours-mcp",
            "workiq", "aws-mcp", "ionoscloud-docs"
        };

        public static readonly string[] ColumnHeaders = new string[] {
            "Agent", "CLI", "Model", "Context", "Effort"
        };

        readonly string installRoot;
        DataGridView grid;
        Panel mcpList;
        Label mcpCaption;
        string mcpShown;
        bool mcpBind;
        List<string> mcpIdOrder = new List<string>();
        Dictionary<string, string> mcpNames = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
        Dictionary<string, string> mcpUrls = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
        Dictionary<string, string> mcpDescs = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
        static readonly Dictionary<string, string[]> KnownMcps = new Dictionary<string, string[]>(StringComparer.OrdinalIgnoreCase)
        {
            { "plan-mcp", new[] { "Plan", "https://plan-mcp.ntsa.uk/mcp", "Plan catalog and skills" } },
            { "priority-mcp", new[] { "Priority", "https://priority-mcp.ntsa.uk/mcp", "Priority catalog and skills" } },
            { "bob-mcp", new[] { "Bob", "https://bob-mcp.ntsa.uk/mcp", "Bob fleet skills" } },
            { "jeeves-mcp", new[] { "Jeeves", "https://jeeves-mcp.ntsa.uk/mcp", "Jeeves chair catalog and health" } },
            { "hours-mcp", new[] { "Hours", "https://hours-mcp.ntsa.uk/mcp", "Hours agent catalog and skills" } },
            { "workiq", new[] { "Work IQ", "https://workiq.svc.cloud.microsoft/mcp", "Outlook mail, calendar, and Teams as the signed-in user" } },
            { "aws-mcp", new[] { "AWS", "https://aws-mcp.us-east-1.api.aws/mcp", "AWS account tools" } },
            { "ionoscloud-docs", new[] { "IONOS Cloud docs", "https://docs.ionos.com/cloud/~gitbook/mcp", "IONOS Cloud public documentation" } },
            { "ask-mcp", new[] { "Ask", "https://ask-mcp.ntsa.uk/mcp", "Ask support-call processing" } },
        };
        Dictionary<string, Dictionary<string, bool>> mcpByAgent =
            new Dictionary<string, Dictionary<string, bool>>(StringComparer.OrdinalIgnoreCase);
        Label status;
        Button refresh;
        Button addMcp;
        Button save;
        Button close;
        int loadBusy;
        int saveBusy;
        int refreshBusy;
        List<Dictionary<string, string>> lastSaved;
        Dictionary<string, List<BobModelsComboRow>> lastClis =
            new Dictionary<string, List<BobModelsComboRow>>(StringComparer.OrdinalIgnoreCase);

        public WeightsForm() : this("") { }

        public WeightsForm(string root)
        {
            installRoot = root ?? "";
            Text = "Bob - Weights";
            FormBorderStyle = FormBorderStyle.FixedDialog;
            StartPosition = FormStartPosition.CenterScreen;
            ClientSize = new Size(800, 620);
            MaximizeBox = false;
            MinimizeBox = false;
            TopMost = true;
            Font = new Font("Segoe UI", 9f);
            ShowIcon = true;
            Icon ico = WeightsIcon() ?? Common.AppIcon();
            if (ico != null) Icon = ico;

            grid = new DataGridView();
            grid.Name = "weightsGrid";
            grid.Location = new Point(12, 12);
            grid.Size = new Size(776, 176);
            grid.RowTemplate.Height = 28;
            grid.ColumnHeadersHeightSizeMode = DataGridViewColumnHeadersHeightSizeMode.DisableResizing;
            grid.ColumnHeadersHeight = 28;
            grid.AllowUserToAddRows = false;
            grid.AllowUserToDeleteRows = false;
            grid.AllowUserToOrderColumns = false;
            grid.RowHeadersVisible = false;
            grid.SelectionMode = DataGridViewSelectionMode.FullRowSelect;
            grid.MultiSelect = false;
            grid.AutoSizeColumnsMode = DataGridViewAutoSizeColumnsMode.Fill;
            grid.DataError += delegate(object s, DataGridViewDataErrorEventArgs e) { e.ThrowException = false; };

            DataGridViewTextBoxColumn colAgent = new DataGridViewTextBoxColumn();
            colAgent.Name = "Agent";
            colAgent.HeaderText = ColumnHeaders[0];
            colAgent.ReadOnly = true;
            DataGridViewTextBoxColumn colCli = new DataGridViewTextBoxColumn();
            colCli.Name = "CLI";
            colCli.HeaderText = ColumnHeaders[1];
            colCli.ReadOnly = true;
            DataGridViewComboBoxColumn colModel = new DataGridViewComboBoxColumn();
            colModel.Name = "Model";
            colModel.HeaderText = ColumnHeaders[2];
            colModel.FlatStyle = FlatStyle.Flat;
            colModel.DisplayStyle = DataGridViewComboBoxDisplayStyle.ComboBox;
            colModel.Items.Add("");
            colModel.FillWeight = 200f; // FR #9993 Model about 2x
            colModel.AutoSizeMode = DataGridViewAutoSizeColumnMode.Fill;
            DataGridViewComboBoxColumn colContext = new DataGridViewComboBoxColumn();
            colContext.Name = "Context";
            colContext.HeaderText = ColumnHeaders[3];
            colContext.FlatStyle = FlatStyle.Flat;
            // FR #8716: start empty+blank only; EditingControlShowing fills from ``clis``.
            colContext.Items.Add("");
            colContext.FillWeight = 50f; // FR #9993 half
            colContext.AutoSizeMode = DataGridViewAutoSizeColumnMode.Fill;
            DataGridViewComboBoxColumn colEffort = new DataGridViewComboBoxColumn();
            colEffort.Name = "Effort";
            colEffort.HeaderText = ColumnHeaders[4];
            colEffort.FlatStyle = FlatStyle.Flat;
            colEffort.Items.Add("");
            colEffort.FillWeight = 50f; // FR #9993 half
            colEffort.AutoSizeMode = DataGridViewAutoSizeColumnMode.Fill;

            grid.Columns.AddRange(new DataGridViewColumn[] { colAgent, colCli, colModel, colContext, colEffort });
            grid.EditingControlShowing += Grid_EditingControlShowing;
            grid.CellValueChanged += Grid_CellValueChanged;

            grid.SelectionChanged += Grid_SelectionChanged;

            mcpCaption = new Label();
            mcpCaption.Name = "weightsMcpCaption";
            mcpCaption.Location = new Point(12, 194);
            mcpCaption.Size = new Size(776, 18);
            mcpCaption.Text = "MCPs";

            mcpList = new Panel();
            mcpList.Name = "weightsMcpList";
            mcpList.Location = new Point(12, 214);
            mcpList.Size = new Size(776, 248);
            mcpList.AutoScroll = true;
            mcpList.BorderStyle = BorderStyle.FixedSingle;
            mcpList.Font = new Font("Segoe UI", 10f);

            Label subtitle = new Label();
            subtitle.Name = "weightsSubtitle";
            subtitle.Location = new Point(12, 470);
            subtitle.Size = new Size(776, 18);
            subtitle.ForeColor = Color.FromArgb(154, 171, 187);
            subtitle.Text = "Select an agent above. The list is that agent's MCPs.";

            status = new Label();
            status.Name = "weightsStatus";
            status.Location = new Point(12, 490);
            status.Size = new Size(776, 32);
            status.Text = "Loading…";

            addMcp = new Button();
            addMcp.Name = "weightsAddMcp";
            addMcp.Text = "Add MCP";
            addMcp.Location = new Point(308, 532);
            addMcp.Size = new Size(128, 28);
            addMcp.Enabled = false;
            addMcp.Click += delegate { AddMcp(); };

            refresh = new Button();
            refresh.Name = "weightsRefresh";
            refresh.Text = "Refresh models";
            refresh.Location = new Point(448, 532);
            refresh.Size = new Size(120, 28);
            refresh.Enabled = false;
            refresh.Click += delegate { BeginRefreshModels(); };

            save = new Button();
            save.Name = "weightsSave";
            save.Text = "Save";
            save.Location = new Point(580, 532);
            save.Size = new Size(88, 28);
            save.Enabled = false; addMcp.Enabled = false;
            save.Click += delegate { BeginSave(); };

            close = new Button();
            close.Text = "Close";
            close.Location = new Point(680, 532);
            close.Size = new Size(88, 28);
            close.Click += delegate { Close(); };

            Controls.Add(grid);
            Controls.Add(mcpCaption);
            Controls.Add(mcpList);
            Controls.Add(subtitle);
            Controls.Add(status);
            Controls.Add(refresh);
            Controls.Add(addMcp);
            Controls.Add(save);
            Controls.Add(close);
            AcceptButton = close;
            CancelButton = close;
            KeyPreview = true;
            KeyDown += delegate(object s, KeyEventArgs e) { if (e.KeyCode == Keys.Escape) Close(); };

            Shown += delegate { BeginLoad(); };
        }

        void BeginLoad()
        {
            if (Interlocked.Exchange(ref loadBusy, 1) == 1) return;
            status.Text = "Loading…";
            save.Enabled = false; addMcp.Enabled = false;
            refresh.Enabled = false;
            string rootCopy = installRoot;
            ThreadPool.QueueUserWorkItem(delegate
            {
                BobModelsResult r = BobModelsClient.Get(rootCopy);
                try
                {
                    if (!IsHandleCreated || IsDisposed) return;
                    BeginInvoke((MethodInvoker)delegate { ApplyLoad(r); });
                }
                catch { }
                finally { Interlocked.Exchange(ref loadBusy, 0); }
            });
        }

        void ApplyLoad(BobModelsResult r)
        {
            if (IsDisposed) return;
            if (r == null || !r.Ok)
            {
                grid.Rows.Clear();
                string err = r != null && !string.IsNullOrEmpty(r.Error) ? r.Error : "GET failed";
                int st = r != null ? r.Status : 0;
                status.Text = "Error: " + err + (st > 0 ? " (" + st + ")" : "");
                status.ForeColor = Color.Firebrick;
                save.Enabled = false; addMcp.Enabled = false;
                refresh.Enabled = true;
                TrayLifecycle.Write(
                    "weights_get",
                    "host", r != null ? (r.UrlHost ?? "") : "",
                    "status", st.ToString(),
                    "rows", "0",
                    "bodyHash", r != null ? (r.BodyHash ?? "") : "",
                    "ok", "0");
                return;
            }
            lastClis = r.Clis ?? new Dictionary<string, List<BobModelsComboRow>>(StringComparer.OrdinalIgnoreCase);
            BindRows(r.Rows);
            status.ForeColor = SystemColors.ControlText;
            int cliN = lastClis != null ? lastClis.Count : 0;
            status.Text = "Loaded " + r.Rows.Count + " row(s) from " + r.UrlHost
                + (cliN > 0 ? ("; valid clis=" + cliN) : "; valid catalog missing");
            save.Enabled = true; addMcp.Enabled = true;
            refresh.Enabled = true;
            TrayLifecycle.Write(
                "weights_get",
                "host", r.UrlHost ?? "",
                "status", r.Status.ToString(),
                "rows", r.Rows.Count.ToString(),
                "clis", cliN.ToString(),
                "bodyHash", r.BodyHash ?? "",
                "ok", "1");
        }

        void BeginRefreshModels()
        {
            if (Interlocked.Exchange(ref refreshBusy, 1) == 1) return;
            refresh.Enabled = false;
            save.Enabled = false; addMcp.Enabled = false;
            status.ForeColor = SystemColors.ControlText;
            status.Text = "Discovering local CLI models…";
            string rootCopy = installRoot;
            ThreadPool.QueueUserWorkItem(delegate
            {
                BobModelsDiscoverResult discovered = BobModelsClient.DiscoverLocalModels();
                BobModelsResult post = null;
                BobModelsResult get = null;
                if (discovered != null && discovered.TotalCount > 0)
                {
                    post = BobModelsClient.PostClientCatalog(rootCopy, discovered.Models);
                    if (post != null && post.Ok)
                        get = BobModelsClient.Get(rootCopy);
                }
                try
                {
                    if (!IsHandleCreated || IsDisposed) return;
                    BeginInvoke((MethodInvoker)delegate { ApplyRefresh(discovered, post, get); });
                }
                catch { }
                finally { Interlocked.Exchange(ref refreshBusy, 0); }
            });
        }

        void ApplyRefresh(BobModelsDiscoverResult discovered, BobModelsResult post, BobModelsResult get)
        {
            if (IsDisposed) return;
            int total = discovered != null ? discovered.TotalCount : 0;
            TrayLifecycle.Write(
                "weights_refresh_discover",
                "total", total.ToString(),
                "grok", discovered != null && discovered.Reasons.ContainsKey("grok") ? discovered.Reasons["grok"] : "",
                "cursor", discovered != null && discovered.Reasons.ContainsKey("cursor") ? discovered.Reasons["cursor"] : "",
                "opencode", discovered != null && discovered.Reasons.ContainsKey("opencode") ? discovered.Reasons["opencode"] : "");

            if (total <= 0)
            {
                // FR #9589: surface per-CLI discover reasons (timeout/auth/not_installed), not only empty.
                status.ForeColor = Color.Firebrick;
                status.Text = FormatDiscoverFailureStatus(discovered);
                refresh.Enabled = true;
                save.Enabled = grid.Rows.Count > 0; addMcp.Enabled = grid.Rows.Count > 0;
                return;
            }

            TrayLifecycle.Write(
                "weights_refresh_post",
                "host", post != null ? (post.UrlHost ?? "") : "",
                "status", post != null ? post.Status.ToString() : "0",
                "bodyHash", post != null ? (post.BodyHash ?? "") : "",
                "ok", post != null && post.Ok ? "1" : "0");

            if (post == null || !post.Ok)
            {
                string err = post != null && !string.IsNullOrEmpty(post.Error) ? post.Error : "POST refresh failed";
                int st = post != null ? post.Status : 0;
                status.ForeColor = Color.Firebrick;
                status.Text = "Refresh failed: " + err + (st > 0 ? " (" + st + ")" : "");
                refresh.Enabled = true;
                save.Enabled = grid.Rows.Count > 0; addMcp.Enabled = grid.Rows.Count > 0;
                return;
            }

            if (get != null && get.Ok)
            {
                lastClis = get.Clis ?? lastClis;
                BindRows(get.Rows);
                int cliN = lastClis != null ? lastClis.Count : 0;
                status.ForeColor = Color.DarkGreen;
                status.Text = "Refreshed " + total + " model(s); clis=" + cliN;
                TrayLifecycle.Write(
                    "weights_refresh_get",
                    "host", get.UrlHost ?? "",
                    "status", get.Status.ToString(),
                    "clis", cliN.ToString(),
                    "ok", "1");
            }
            else
            {
                if (post.Clis != null && post.Clis.Count > 0)
                    lastClis = post.Clis;
                List<Dictionary<string, string>> rows = ReadGridRows();
                if (rows.Count > 0) BindRows(rows);
                status.ForeColor = Color.DarkOrange;
                status.Text = "Posted catalog; GET rebind incomplete";
            }
            refresh.Enabled = true;
            save.Enabled = true; addMcp.Enabled = true;
        }

        void BeginSave()
        {
            if (Interlocked.Exchange(ref saveBusy, 1) == 1) return;
            List<Dictionary<string, string>> rows = ReadGridRows();
            lastSaved = rows;
            save.Enabled = false; addMcp.Enabled = false;
            refresh.Enabled = false;
            status.ForeColor = SystemColors.ControlText;
            status.Text = "Saving…";
            string rootCopy = installRoot;
            ThreadPool.QueueUserWorkItem(delegate
            {
                BobModelsResult put = BobModelsClient.Save(rootCopy, rows);
                BobModelsResult get = null;
                bool match = false;
                if (put != null && put.Ok)
                {
                    get = BobModelsClient.Get(rootCopy);
                    if (get != null && get.Ok)
                        match = BobModelsClient.RowsMatch(rows, get.Rows);
                }
                try
                {
                    if (!IsHandleCreated || IsDisposed) return;
                    BeginInvoke((MethodInvoker)delegate { ApplySave(put, get, match, rows); });
                }
                catch { }
                finally { Interlocked.Exchange(ref saveBusy, 0); }
            });
        }

        void ApplySave(BobModelsResult put, BobModelsResult get, bool match, List<Dictionary<string, string>> saved)
        {
            if (IsDisposed) return;
            TrayLifecycle.Write(
                "weights_save",
                "method", put != null ? (put.Method ?? "PUT") : "PUT",
                "status", put != null ? put.Status.ToString() : "0",
                "bodyHash", put != null ? (put.BodyHash ?? "") : "",
                "ok", put != null && put.Ok ? "1" : "0");

            if (put == null || !put.Ok)
            {
                string err = put != null && !string.IsNullOrEmpty(put.Error) ? put.Error : "PUT failed";
                int st = put != null ? put.Status : 0;
                status.ForeColor = Color.Firebrick;
                status.Text = "Save failed: " + err + (st > 0 ? " (" + st + ")" : "");
                save.Enabled = true; addMcp.Enabled = true;
                refresh.Enabled = true;
                return;
            }

            if (get != null && get.Ok)
            {
                lastClis = get.Clis ?? lastClis;
                BindRows(get.Rows);
            }

            TrayLifecycle.Write("weights_reload_match", "match", match ? "true" : "false");
            status.ForeColor = match ? Color.DarkGreen : Color.DarkOrange;
            status.Text = match ? "Saved" : ("Mismatch: " + FirstDiff(saved, get != null ? get.Rows : null));
            save.Enabled = true; addMcp.Enabled = true;
            refresh.Enabled = true;
        }

        void BindRows(List<Dictionary<string, string>> rows)
        {
            mcpBind = true;
            grid.Rows.Clear();
            if (rows == null) return;
            for (int i = 0; i < rows.Count; i++)
            {
                int idx = grid.Rows.Add();
                DataGridViewRow row = grid.Rows[idx];
                string cli = Get(rows[i], "cli");
                row.Cells[0].Value = Get(rows[i], "agent");
                row.Cells[1].Value = cli;
                string model = KeepStored(BobModelsClient.ModelsForCli(lastClis, cli), Get(rows[i], "model"), "");
                string ctx = KeepStored(BobModelsClient.ContextsFor(lastClis, cli, model), Get(rows[i], "context"), BobModelsClient.DefaultGrokSetting(cli, model, "context"));
                string effort = KeepStored(BobModelsClient.EffortsFor(lastClis, cli, model), Get(rows[i], "effort"), BobModelsClient.DefaultGrokSetting(cli, model, "effort"));
                ApplyComboCell(row, 2, BobModelsClient.ModelsForCli(lastClis, cli), model);
                ApplyComboCell(row, 3, BobModelsClient.ContextsFor(lastClis, cli, model), ctx);
                ApplyComboCell(row, 4, BobModelsClient.EffortsFor(lastClis, cli, model), effort);
            }
            RememberMcps(rows);
            mcpBind = false;
            if (grid.Rows.Count > 0)
            {
                grid.ClearSelection();
                grid.Rows[0].Selected = true;
                grid.CurrentCell = grid.Rows[0].Cells[0];
            }
            ShowSelectedMcps();
        }

        void RememberMcps(List<Dictionary<string, string>> rows)
        {
            mcpByAgent.Clear();
            mcpNames.Clear();
            mcpUrls.Clear();
            mcpDescs.Clear();
            mcpIdOrder = McpIdsFor(rows);
            mcpShown = null;
            for (int m = 0; m < mcpIdOrder.Count; m++)
            {
                string id = mcpIdOrder[m];
                string[] known;
                if (!KnownMcps.TryGetValue(id, out known) || known == null || known.Length < 3)
                    known = new[] { id, "", "" };
                mcpNames[id] = known[0];
                mcpUrls[id] = known[1];
                mcpDescs[id] = known[2];
            }
            if (rows == null) return;
            for (int i = 0; i < rows.Count; i++)
            {
                string agent = Get(rows[i], "agent");
                if (agent.Length == 0) continue;
                Dictionary<string, bool> flags = new Dictionary<string, bool>(StringComparer.OrdinalIgnoreCase);
                for (int m = 0; m < mcpIdOrder.Count; m++)
                    flags[mcpIdOrder[m]] = McpOn(Get(rows[i], "mcp:" + mcpIdOrder[m]));
                mcpByAgent[agent] = flags;
                foreach (string key in rows[i].Keys)
                {
                    if (key == null) continue;
                    if (key.StartsWith("mcp-name:", StringComparison.OrdinalIgnoreCase))
                    {
                        string id = key.Substring(9);
                        string name = Get(rows[i], key);
                        if (id.Length > 0 && name.Length > 0) mcpNames[id] = name;
                    }
                    else if (key.StartsWith("mcp-url:", StringComparison.OrdinalIgnoreCase))
                    {
                        string id = key.Substring(8);
                        string url = Get(rows[i], key);
                        if (id.Length > 0 && url.Length > 0) mcpUrls[id] = url;
                    }
                    else if (key.StartsWith("mcp-desc:", StringComparison.OrdinalIgnoreCase))
                    {
                        string id = key.Substring(9);
                        string desc = Get(rows[i], key);
                        if (id.Length > 0 && desc.Length > 0) mcpDescs[id] = desc;
                    }
                }
            }
        }

        void Grid_SelectionChanged(object sender, EventArgs e)
        {
            if (mcpBind) return;
            ShowSelectedMcps();
        }

        void ShowSelectedMcps()
        {
            FlushShownMcps();
            string agent = "";
            if (grid != null && grid.CurrentRow != null && !grid.CurrentRow.IsNewRow)
                agent = Cell(grid.CurrentRow, 0);
            mcpShown = agent;
            mcpCaption.Text = agent.Length == 0 ? "MCPs" : ("MCPs for " + agent);
            mcpList.Controls.Clear();
            if (agent.Length == 0) return;
            Dictionary<string, bool> flags;
            if (!mcpByAgent.TryGetValue(agent, out flags) || flags == null)
            {
                flags = new Dictionary<string, bool>(StringComparer.OrdinalIgnoreCase);
                mcpByAgent[agent] = flags;
            }
            int y = 4;
            for (int m = 0; m < mcpIdOrder.Count; m++)
            {
                string id = mcpIdOrder[m];
                string shown;
                if (!mcpDescs.TryGetValue(id, out shown) || shown.Length == 0) continue;
                bool on;
                if (!flags.TryGetValue(id, out on)) on = false;
                string name;
                if (!mcpNames.TryGetValue(id, out name) || name.Length == 0) name = id;
                CheckBox box = new CheckBox();
                box.Name = "weightsMcpCheck";
                box.Tag = id;
                box.Text = name;
                box.Checked = on;
                box.AutoSize = true;
                box.Location = new Point(8, y);
                mcpList.Controls.Add(box);
                y += 22;
                Label descLab = new Label();
                descLab.Name = "weightsMcpDescription";
                descLab.Text = shown;
                descLab.AutoSize = true;
                descLab.MaximumSize = new Size(720, 0);
                descLab.ForeColor = Color.FromArgb(90, 106, 122);
                descLab.Location = new Point(28, y);
                mcpList.Controls.Add(descLab);
                y += 20;
            }
        }

        void AddMcp()
        {
            FlushShownMcps();
            string name;
            string url;
            string desc;
            if (!PromptMcp(out name, out url, out desc)) return;
            name = (name ?? "").Trim();
            url = (url ?? "").Trim();
            desc = (desc ?? "").Trim();
            string id = McpIdFromName(name);
            if (name.Length == 0 || !McpIdOk(id))
            {
                status.ForeColor = Color.Firebrick;
                status.Text = "MCP name must start with a letter or digit and use only letters, digits, and hyphens";
                return;
            }
            if (!UrlOk(url))
            {
                status.ForeColor = Color.Firebrick;
                status.Text = "MCP URL must start with http:// or https://";
                return;
            }
            if (desc.Length == 0)
            {
                status.ForeColor = Color.Firebrick;
                status.Text = "MCP description is required";
                return;
            }
            if (mcpIdOrder == null) mcpIdOrder = new List<string>(McpIds);
            for (int i = 0; i < mcpIdOrder.Count; i++)
            {
                if (string.Equals(mcpIdOrder[i], id, StringComparison.OrdinalIgnoreCase))
                {
                    status.ForeColor = SystemColors.ControlText;
                    status.Text = name + " is already listed";
                    return;
                }
            }
            mcpIdOrder.Add(id);
            mcpNames[id] = name;
            mcpUrls[id] = url;
            mcpDescs[id] = desc;
            foreach (KeyValuePair<string, Dictionary<string, bool>> pair in mcpByAgent)
            {
                if (pair.Value != null) pair.Value[id] = false;
            }
            ShowSelectedMcps();
            status.ForeColor = SystemColors.ControlText;
            status.Text = "Added " + name + ". Save to keep it.";
        }

        static string McpIdFromName(string name)
        {
            string s = (name ?? "").Trim().ToLowerInvariant();
            StringBuilder b = new StringBuilder();
            for (int i = 0; i < s.Length; i++)
            {
                char c = s[i];
                if (char.IsLetterOrDigit(c)) b.Append(c);
                else if (c == ' ' || c == '_' || c == '-') b.Append('-');
            }
            return b.ToString();
        }

        static bool UrlOk(string url)
        {
            if (string.IsNullOrEmpty(url) || url.Length > 300) return false;
            return url.StartsWith("https://", StringComparison.OrdinalIgnoreCase)
                || url.StartsWith("http://", StringComparison.OrdinalIgnoreCase);
        }

        static bool McpIdOk(string id)
        {
            if (string.IsNullOrEmpty(id) || id.Length > 64) return false;
            if (!char.IsLetterOrDigit(id[0])) return false;
            for (int i = 0; i < id.Length; i++)
            {
                char c = id[i];
                if (!char.IsLetterOrDigit(c) && c != '-') return false;
            }
            return true;
        }

        bool PromptMcp(out string name, out string url, out string desc)
        {
            name = "";
            url = "";
            desc = "";
            using (Form dlg = new Form())
            {
                dlg.Text = "Add MCP";
                dlg.FormBorderStyle = FormBorderStyle.FixedDialog;
                dlg.StartPosition = FormStartPosition.CenterParent;
                dlg.ClientSize = new Size(420, 228);
                dlg.MinimizeBox = false;
                dlg.MaximizeBox = false;
                dlg.ShowInTaskbar = false;
                Label nameLab = new Label();
                nameLab.Text = "Name";
                nameLab.Location = new Point(12, 12);
                nameLab.AutoSize = true;
                TextBox nameBox = new TextBox();
                nameBox.Name = "weightsAddMcpName";
                nameBox.Location = new Point(12, 32);
                nameBox.Size = new Size(396, 22);
                Label descLab = new Label();
                descLab.Text = "Description";
                descLab.Location = new Point(12, 62);
                descLab.AutoSize = true;
                TextBox descBox = new TextBox();
                descBox.Name = "weightsAddMcpDescription";
                descBox.Location = new Point(12, 82);
                descBox.Size = new Size(396, 22);
                Label urlLab = new Label();
                urlLab.Text = "URL";
                urlLab.Location = new Point(12, 112);
                urlLab.AutoSize = true;
                TextBox urlBox = new TextBox();
                urlBox.Name = "weightsAddMcpUrl";
                urlBox.Location = new Point(12, 132);
                urlBox.Size = new Size(396, 22);
                Button ok = new Button();
                ok.Text = "Add";
                ok.DialogResult = DialogResult.OK;
                ok.Location = new Point(248, 184);
                ok.Size = new Size(75, 28);
                Button cancel = new Button();
                cancel.Text = "Cancel";
                cancel.DialogResult = DialogResult.Cancel;
                cancel.Location = new Point(332, 184);
                cancel.Size = new Size(75, 28);
                dlg.Controls.Add(nameLab);
                dlg.Controls.Add(nameBox);
                dlg.Controls.Add(descLab);
                dlg.Controls.Add(descBox);
                dlg.Controls.Add(urlLab);
                dlg.Controls.Add(urlBox);
                dlg.Controls.Add(ok);
                dlg.Controls.Add(cancel);
                dlg.AcceptButton = ok;
                dlg.CancelButton = cancel;
                if (dlg.ShowDialog(this) != DialogResult.OK) return false;
                name = nameBox.Text;
                url = urlBox.Text;
                desc = descBox.Text;
                return true;
            }
        }

        void FlushShownMcps()
        {
            if (mcpShown == null || mcpShown.Length == 0 || mcpList == null) return;
            Dictionary<string, bool> flags;
            if (!mcpByAgent.TryGetValue(mcpShown, out flags) || flags == null)
            {
                flags = new Dictionary<string, bool>(StringComparer.OrdinalIgnoreCase);
                mcpByAgent[mcpShown] = flags;
            }
            foreach (Control c in mcpList.Controls)
            {
                CheckBox box = c as CheckBox;
                if (box == null) continue;
                string id = box.Tag as string ?? "";
                if (id.Length == 0) continue;
                flags[id] = box.Checked;
            }
        }

        static List<string> McpIdsFor(List<Dictionary<string, string>> rows)
        {
            List<string> ids = new List<string>();
            for (int i = 0; i < McpIds.Length; i++) ids.Add(McpIds[i]);
            if (rows == null) return ids;
            for (int r = 0; r < rows.Count; r++)
            {
                foreach (string key in rows[r].Keys)
                {
                    if (key == null || key.Length < 5) continue;
                    if (!key.StartsWith("mcp:", StringComparison.OrdinalIgnoreCase)) continue;
                    string id = key.Substring(4);
                    if (id.Length == 0) continue;
                    bool seen = false;
                    for (int i = 0; i < ids.Count; i++)
                    {
                        if (string.Equals(ids[i], id, StringComparison.OrdinalIgnoreCase)) { seen = true; break; }
                    }
                    if (!seen) ids.Add(id);
                }
            }
            return ids;
        }

        void ApplyComboCell(DataGridViewRow row, int colIndex, List<string> allowed, string selected)
        {
            DataGridViewComboBoxCell cell = row.Cells[colIndex] as DataGridViewComboBoxCell;
            if (cell == null)
            {
                row.Cells[colIndex].Value = selected ?? "";
                return;
            }
            cell.Items.Clear();
            cell.Items.Add("");
            string chosen = selected ?? "";
            bool chosenListed = chosen.Length == 0;
            if (allowed != null)
            {
                for (int i = 0; i < allowed.Count; i++)
                {
                    string v = allowed[i] ?? "";
                    if (v.Length == 0) continue;
                    cell.Items.Add(v);
                    if (string.Equals(v, chosen, StringComparison.Ordinal)) chosenListed = true;
                }
            }
            if (!chosenListed) cell.Items.Add(chosen);
            cell.Value = chosen;
        }

        static string KeepStored(List<string> allowed, string stored, string fallback)
        {
            string v = stored ?? "";
            if (v.Length > 0) return v;
            string fb = fallback ?? "";
            if (OnlyIfAllowed(allowed, fb).Length > 0) return fb;
            return "";
        }

        static string FirstDiff(List<Dictionary<string, string>> sent, List<Dictionary<string, string>> got)
        {
            if (sent == null || got == null) return "no reload";
            if (sent.Count != got.Count) return "agent count " + sent.Count + " vs " + got.Count;
            Dictionary<string, Dictionary<string, string>> by = new Dictionary<string, Dictionary<string, string>>(StringComparer.OrdinalIgnoreCase);
            for (int i = 0; i < got.Count; i++) by[Get(got[i], "agent")] = got[i];
            string[] fields = new string[] { "cli", "model", "context", "effort" };
            for (int i = 0; i < sent.Count; i++)
            {
                string agent = Get(sent[i], "agent");
                Dictionary<string, string> other;
                if (!by.TryGetValue(agent, out other)) return agent + " missing";
                for (int f = 0; f < fields.Length; f++)
                {
                    string field = fields[f];
                    if (!string.Equals(Get(sent[i], field), Get(other, field), StringComparison.Ordinal))
                        return agent + " " + field;
                }
                for (int m = 0; m < McpIds.Length; m++)
                {
                    string key = "mcp:" + McpIds[m];
                    if (McpOn(Get(sent[i], key)) != McpOn(Get(other, key)))
                        return agent + " " + McpIds[m];
                }
            }
            return "saved";
        }

        static string OnlyIfAllowed(List<string> allowed, string value)
        {
            string v = value ?? "";
            if (v.Length == 0) return "";
            if (allowed == null) return "";
            for (int i = 0; i < allowed.Count; i++)
            {
                if (string.Equals(allowed[i], v, StringComparison.Ordinal)) return v;
            }
            return "";
        }

        void Grid_EditingControlShowing(object sender, DataGridViewEditingControlShowingEventArgs e)
        {
            ComboBox cb = e.Control as ComboBox;
            if (cb == null || grid.CurrentCell == null) return;
            int col = grid.CurrentCell.ColumnIndex;
            if (col < 2 || col > 4) return;
            DataGridViewRow row = grid.Rows[grid.CurrentCell.RowIndex];
            string cli = Cell(row, 1);
            string model = Cell(row, 2);
            List<string> allowed;
            if (col == 2) allowed = BobModelsClient.ModelsForCli(lastClis, cli);
            else if (col == 3) allowed = BobModelsClient.ContextsFor(lastClis, cli, model);
            else allowed = BobModelsClient.EffortsFor(lastClis, cli, model);
            string current = Convert.ToString(cb.SelectedItem) ?? "";
            cb.Items.Clear();
            cb.Items.Add("");
            if (allowed != null)
            {
                for (int i = 0; i < allowed.Count; i++)
                {
                    string v = allowed[i] ?? "";
                    if (v.Length > 0) cb.Items.Add(v);
                }
            }
            if (OnlyIfAllowed(allowed, current).Length > 0 || current.Length == 0)
                cb.SelectedItem = current;
            else
                cb.SelectedItem = "";
        }

        void Grid_CellValueChanged(object sender, DataGridViewCellEventArgs e)
        {
            if (e.RowIndex < 0 || e.ColumnIndex != 2) return;
            if (grid == null || e.RowIndex >= grid.Rows.Count) return;
            DataGridViewRow row = grid.Rows[e.RowIndex];
            string cli = Cell(row, 1);
            string model = Cell(row, 2);
            string ctx = KeepStored(BobModelsClient.ContextsFor(lastClis, cli, model), Cell(row, 3), BobModelsClient.DefaultGrokSetting(cli, model, "context"));
            string effort = KeepStored(BobModelsClient.EffortsFor(lastClis, cli, model), Cell(row, 4), BobModelsClient.DefaultGrokSetting(cli, model, "effort"));
            ApplyComboCell(row, 3, BobModelsClient.ContextsFor(lastClis, cli, model), ctx);
            ApplyComboCell(row, 4, BobModelsClient.EffortsFor(lastClis, cli, model), effort);
        }

        List<Dictionary<string, string>> ReadGridRows()
        {
            List<Dictionary<string, string>> rows = new List<Dictionary<string, string>>();
            for (int i = 0; i < grid.Rows.Count; i++)
            {
                DataGridViewRow gr = grid.Rows[i];
                if (gr.IsNewRow) continue;
                Dictionary<string, string> row = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
                row["agent"] = Cell(gr, 0);
                row["cli"] = Cell(gr, 1);
                row["model"] = Cell(gr, 2);
                row["context"] = Cell(gr, 3);
                row["effort"] = Cell(gr, 4);
                CopyMcpChecks(row);
                if (row["agent"].Length == 0) continue;
                rows.Add(row);
            }
            return rows;
        }

        static string Cell(DataGridViewRow row, int i)
        {
            object v = row.Cells[i].Value;
            if (v is bool) return ((bool)v) ? "true" : "false";
            return v == null ? "" : Convert.ToString(v).Trim();
        }

        void CopyMcpChecks(Dictionary<string, string> row)
        {
            FlushShownMcps();
            string agent = Get(row, "agent");
            Dictionary<string, bool> flags = null;
            if (agent.Length > 0) mcpByAgent.TryGetValue(agent, out flags);
            List<string> ids = mcpIdOrder != null && mcpIdOrder.Count > 0 ? mcpIdOrder : new List<string>(McpIds);
            for (int m = 0; m < ids.Count; m++)
            {
                bool on = false;
                if (flags != null) flags.TryGetValue(ids[m], out on);
                row["mcp:" + ids[m]] = on ? "true" : "false";
                string name;
                if (!mcpNames.TryGetValue(ids[m], out name) || name.Length == 0) name = ids[m];
                string url;
                if (!mcpUrls.TryGetValue(ids[m], out url)) url = "";
                string desc;
                if (!mcpDescs.TryGetValue(ids[m], out desc) || desc.Length == 0) continue;
                row["mcp-name:" + ids[m]] = name;
                row["mcp-url:" + ids[m]] = url;
                row["mcp-desc:" + ids[m]] = desc;
            }
        }

        static bool McpOn(string value)
        {
            string v = (value ?? "").Trim().ToLowerInvariant();
            return v == "true" || v == "1" || v == "yes" || v == "on";
        }

        static string Get(Dictionary<string, string> row, string key)
        {
            if (row == null) return "";
            string v;
            if (!row.TryGetValue(key, out v) || v == null) return "";
            return v;
        }

        [System.Runtime.InteropServices.DllImport("user32.dll", CharSet = System.Runtime.InteropServices.CharSet.Auto)]
        static extern bool DestroyIcon(IntPtr handle);

        static Icon WeightsIcon()
        {
            Bitmap bmp = new Bitmap(32, 32, System.Drawing.Imaging.PixelFormat.Format32bppArgb);
            using (Graphics g = Graphics.FromImage(bmp))
            {
                g.Clear(Color.Transparent);
                g.SmoothingMode = System.Drawing.Drawing2D.SmoothingMode.AntiAlias;
                using (Pen beam = new Pen(Color.FromArgb(27, 54, 93), 2.6f))
                using (Pen post = new Pen(Color.FromArgb(27, 54, 93), 2.8f))
                using (Brush pan = new SolidBrush(Color.FromArgb(47, 111, 176)))
                using (Brush knob = new SolidBrush(Color.FromArgb(27, 54, 93)))
                {
                    g.DrawLine(post, 16, 5, 16, 24);
                    g.FillEllipse(knob, 13, 3, 6, 6);
                    g.DrawLine(beam, 4, 9, 28, 9);
                    g.FillEllipse(pan, 1, 12, 10, 8);
                    g.FillEllipse(pan, 21, 12, 10, 8);
                    g.DrawLine(post, 7, 26, 25, 26);
                }
            }
            IntPtr h = bmp.GetHicon();
            Icon raw = Icon.FromHandle(h);
            Icon clone = (Icon)raw.Clone();
            DestroyIcon(h);
            bmp.Dispose();
            return clone;
        }

        public static string DumpColumnHeaders()
        {
            return string.Join("\r\n", ColumnHeaders) + "\r\n";
        }

        /// <summary>FR #9266: exit-before-UI evidence for Refresh models control.</summary>
        public static string DumpRefreshButton()
        {
            return "weightsRefresh\tRefresh models\r\n";
        }

        /// <summary>FR #9589: status text when discover returns 0 models.</summary>
        public static string FormatDiscoverFailureStatus(BobModelsDiscoverResult discovered)
        {
            string grok = ReasonOf(discovered, "grok");
            string cursor = ReasonOf(discovered, "cursor");
            string opencode = ReasonOf(discovered, "opencode");
            return "Refresh failed: no local CLI models"
                + " (grok=" + grok
                + " cursor=" + cursor
                + " opencode=" + opencode + ")";
        }

        static string ReasonOf(BobModelsDiscoverResult discovered, string cli)
        {
            if (discovered == null || discovered.Reasons == null) return "unknown";
            string v;
            if (!discovered.Reasons.TryGetValue(cli, out v) || string.IsNullOrEmpty(v))
                return "unknown";
            return v;
        }

        /// <summary>FR #9589: headless discover summary (total + per-CLI reason/count).</summary>
        public static string DumpDiscoverSummary(BobModelsDiscoverResult discovered)
        {
            StringBuilder sb = new StringBuilder();
            int total = discovered != null ? discovered.TotalCount : 0;
            sb.Append("total\t").Append(total).Append("\r\n");
            string[] clis = new string[] { "grok", "cursor", "opencode" };
            for (int i = 0; i < clis.Length; i++)
            {
                string cli = clis[i];
                string reason = ReasonOf(discovered, cli);
                int n = 0;
                if (discovered != null && discovered.Models != null && discovered.Models.ContainsKey(cli)
                    && discovered.Models[cli] != null)
                    n = discovered.Models[cli].Count;
                sb.Append(cli).Append('\t').Append(reason).Append('\t').Append(n).Append("\r\n");
            }
            return sb.ToString();
        }

        public static string DumpValidOptions(Dictionary<string, List<BobModelsComboRow>> clis)
        {
            // FR #8716 evidence: one line per allowed (cli, model, context, effort).
            StringBuilder sb = new StringBuilder();
            sb.Append("cli\tmodel\tcontext\teffort\r\n");
            if (clis == null) return sb.ToString();
            List<string> keys = new List<string>(clis.Keys);
            keys.Sort(StringComparer.OrdinalIgnoreCase);
            for (int i = 0; i < keys.Count; i++)
            {
                string cli = keys[i];
                List<BobModelsComboRow> rows = clis[cli];
                if (rows == null) continue;
                for (int r = 0; r < rows.Count; r++)
                {
                    BobModelsComboRow row = rows[r];
                    List<string> contexts = row.Contexts != null && row.Contexts.Count > 0
                        ? row.Contexts : new List<string>(new string[] { "" });
                    List<string> efforts = row.Efforts != null && row.Efforts.Count > 0
                        ? row.Efforts : new List<string>(new string[] { "" });
                    for (int c = 0; c < contexts.Count; c++)
                    {
                        for (int e = 0; e < efforts.Count; e++)
                        {
                            sb.Append(cli);
                            sb.Append('\t');
                            sb.Append(row.Model ?? "");
                            sb.Append('\t');
                            sb.Append(contexts[c] ?? "");
                            sb.Append('\t');
                            sb.Append(efforts[e] ?? "");
                            sb.Append("\r\n");
                        }
                    }
                }
            }
            return sb.ToString();
        }
    }
}
