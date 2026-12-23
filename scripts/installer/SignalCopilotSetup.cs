using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Text;
using System.IO;
using System.IO.Compression;
using System.Net;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using Microsoft.Win32;

namespace SignalCopilotSetup
{
    internal static class Brand
    {
        public static readonly Color Navy = Color.FromArgb(11, 18, 32);
        public static readonly Color Navy2 = Color.FromArgb(17, 29, 52);
        public static readonly Color Surface = Color.FromArgb(248, 250, 252);
        public static readonly Color Ink = Color.FromArgb(15, 23, 42);
        public static readonly Color Muted = Color.FromArgb(100, 116, 139);
        public static readonly Color Line = Color.FromArgb(226, 232, 240);
        public static readonly Color Amber = Color.FromArgb(245, 158, 11);
        public static readonly Color Amber2 = Color.FromArgb(251, 191, 36);
        public static readonly Color Blue = Color.FromArgb(14, 165, 233);
        public static readonly Color Green = Color.FromArgb(22, 163, 74);

        private static Bitmap _logo;

        public static Bitmap Logo
        {
            get
            {
                if (_logo == null) _logo = LoadLogo();
                return _logo;
            }
        }

        private static Bitmap LoadLogo()
        {
            try
            {
                using (Stream s = Assembly.GetExecutingAssembly().GetManifestResourceStream("SignalCopilot.logo.png"))
                {
                    if (s != null)
                    {
                        using (Bitmap tmp = new Bitmap(s))
                        {
                            return new Bitmap(tmp);
                        }
                    }
                }
            }
            catch { }
            return null;
        }

        public static GraphicsPath RoundedRect(Rectangle r, int radius)
        {
            GraphicsPath path = new GraphicsPath();
            if (radius <= 0 || r.Width <= 0 || r.Height <= 0)
            {
                path.AddRectangle(r);
                return path;
            }
            int d = Math.Min(radius * 2, Math.Min(r.Width, r.Height));
            path.AddArc(r.X, r.Y, d, d, 180, 90);
            path.AddArc(r.Right - d, r.Y, d, d, 270, 90);
            path.AddArc(r.Right - d, r.Bottom - d, d, d, 0, 90);
            path.AddArc(r.X, r.Bottom - d, d, d, 90, 90);
            path.CloseFigure();
            return path;
        }

        public static float Scale(Graphics g)
        {
            return g.DpiX / 96f;
        }

        public static int S(float logical, float scale)
        {
            return (int)Math.Round(logical * scale);
        }
    }

    public class RoundedPanel : Panel
    {
        public Color FillColor { get; set; }
        public Color BorderColor { get; set; }
        public int BorderWidth { get; set; }
        public int CornerRadius { get; set; }

        public RoundedPanel()
        {
            SetStyle(
                ControlStyles.UserPaint | ControlStyles.AllPaintingInWmPaint |
                ControlStyles.OptimizedDoubleBuffer | ControlStyles.ResizeRedraw, true);
            FillColor = Color.White;
            BorderColor = Brand.Line;
            BorderWidth = 1;
            CornerRadius = 14;
            BackColor = Brand.Surface;
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            base.OnPaint(e);
            Graphics g = e.Graphics;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            float s = Brand.Scale(g);
            Rectangle rect = new Rectangle(0, 0, Width - 1, Height - 1);
            using (GraphicsPath path = Brand.RoundedRect(rect, Brand.S(CornerRadius, s)))
            {
                using (SolidBrush brush = new SolidBrush(FillColor)) g.FillPath(brush, path);
                if (BorderWidth > 0)
                {
                    using (Pen pen = new Pen(BorderColor, BorderWidth)) g.DrawPath(pen, path);
                }
            }
        }
    }

    public class ModernButton : Control
    {
        public bool Primary { get; set; }
        private bool _hover;
        private bool _down;

        public ModernButton()
        {
            SetStyle(
                ControlStyles.UserPaint | ControlStyles.AllPaintingInWmPaint |
                ControlStyles.OptimizedDoubleBuffer | ControlStyles.ResizeRedraw |
                ControlStyles.Selectable, true);
            Font = new Font("Segoe UI", 9.5f, FontStyle.Bold);
            Cursor = Cursors.Hand;
            TabStop = true;
            BackColor = Brand.Surface;
        }

        protected override void OnMouseEnter(EventArgs e)
        {
            _hover = true;
            Invalidate();
            base.OnMouseEnter(e);
        }

        protected override void OnMouseLeave(EventArgs e)
        {
            _hover = false;
            _down = false;
            Invalidate();
            base.OnMouseLeave(e);
        }

        protected override void OnMouseDown(MouseEventArgs e)
        {
            if (e.Button == MouseButtons.Left)
            {
                _down = true;
                Focus();
                Invalidate();
            }
            base.OnMouseDown(e);
        }

        protected override void OnMouseUp(MouseEventArgs e)
        {
            if (e.Button == MouseButtons.Left && _down)
            {
                _down = false;
                Invalidate();
                if (ClientRectangle.Contains(e.Location)) OnClick(EventArgs.Empty);
            }
            base.OnMouseUp(e);
        }

        protected override void OnKeyDown(KeyEventArgs e)
        {
            if (e.KeyCode == Keys.Enter || e.KeyCode == Keys.Space)
            {
                OnClick(EventArgs.Empty);
                e.Handled = true;
            }
            base.OnKeyDown(e);
        }

        protected override void OnEnabledChanged(EventArgs e)
        {
            Invalidate();
            base.OnEnabledChanged(e);
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            base.OnPaint(e);
            Graphics g = e.Graphics;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            float s = Brand.Scale(g);

            Color bg1, bg2, fg, border;
            if (!Enabled)
            {
                bg1 = Color.FromArgb(241, 245, 249);
                bg2 = bg1;
                fg = Color.FromArgb(148, 163, 184);
                border = Color.FromArgb(226, 232, 240);
            }
            else if (Primary)
            {
                bg1 = _down ? Color.FromArgb(217, 119, 6) : (_hover ? Color.FromArgb(251, 191, 36) : Brand.Amber);
                bg2 = _down ? Color.FromArgb(180, 83, 9) : (_hover ? Color.FromArgb(253, 224, 71) : Brand.Amber2);
                fg = Color.FromArgb(30, 41, 59);
                border = Color.Transparent;
            }
            else
            {
                bg1 = _down ? Color.FromArgb(226, 232, 240) : (_hover ? Color.FromArgb(241, 245, 249) : Color.White);
                bg2 = bg1;
                fg = Color.FromArgb(51, 65, 85);
                border = Color.FromArgb(203, 213, 225);
            }

            Rectangle rect = new Rectangle(0, 0, Width - 1, Height - 1);
            using (GraphicsPath path = Brand.RoundedRect(rect, Brand.S(10, s)))
            {
                if (bg1 == bg2)
                {
                    using (SolidBrush b = new SolidBrush(bg1)) g.FillPath(b, path);
                }
                else
                {
                    using (LinearGradientBrush b = new LinearGradientBrush(rect, bg1, bg2, 90f)) g.FillPath(b, path);
                }
                if (border != Color.Transparent)
                {
                    using (Pen pen = new Pen(border, 1f)) g.DrawPath(pen, path);
                }
            }

            TextRenderer.DrawText(
                g, Text, Font, ClientRectangle, fg,
                TextFormatFlags.HorizontalCenter | TextFormatFlags.VerticalCenter |
                TextFormatFlags.SingleLine | TextFormatFlags.EndEllipsis | TextFormatFlags.NoPrefix);
        }
    }

    public class ModernProgressBar : Control
    {
        private double _value;

        public double Value
        {
            get { return _value; }
            set
            {
                _value = Math.Max(0, Math.Min(100, value));
                Invalidate();
            }
        }

        public ModernProgressBar()
        {
            SetStyle(
                ControlStyles.UserPaint | ControlStyles.AllPaintingInWmPaint |
                ControlStyles.OptimizedDoubleBuffer | ControlStyles.ResizeRedraw, true);
            BackColor = Brand.Surface;
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            base.OnPaint(e);
            Graphics g = e.Graphics;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            Rectangle track = new Rectangle(0, 0, Width - 1, Height - 1);
            int radius = Math.Max(2, Height / 2);
            using (GraphicsPath path = Brand.RoundedRect(track, radius))
            {
                using (SolidBrush b = new SolidBrush(Color.FromArgb(226, 232, 240))) g.FillPath(b, path);
            }
            int fillWidth = (int)Math.Round((Width - 1) * _value / 100.0);
            if (fillWidth >= 2)
            {
                Rectangle fill = new Rectangle(0, 0, fillWidth, Height - 1);
                using (GraphicsPath path = Brand.RoundedRect(fill, Math.Min(radius, fillWidth / 2)))
                {
                    using (LinearGradientBrush b = new LinearGradientBrush(
                        new Rectangle(0, 0, Math.Max(1, Width - 1), Math.Max(1, Height - 1)),
                        Brand.Amber, Brand.Amber2, 0f))
                    {
                        g.FillPath(b, path);
                    }
                }
            }
        }
    }

    public class OptionRow : Control
    {
        private bool _checked;
        private bool _hover;
        private readonly Font _titleFont = new Font("Segoe UI", 9.75f, FontStyle.Bold);
        private readonly Font _descFont = new Font("Segoe UI", 8.25f);

        public string Title { get; set; }
        public string Description { get; set; }

        public bool Checked
        {
            get { return _checked; }
            set
            {
                _checked = value;
                Invalidate();
            }
        }

        public OptionRow()
        {
            SetStyle(
                ControlStyles.UserPaint | ControlStyles.AllPaintingInWmPaint |
                ControlStyles.OptimizedDoubleBuffer | ControlStyles.ResizeRedraw |
                ControlStyles.Selectable, true);
            Height = 56;
            BackColor = Color.White;
            Cursor = Cursors.Hand;
            TabStop = true;
            Title = "";
            Description = "";
        }

        protected override void OnMouseEnter(EventArgs e)
        {
            _hover = true;
            Invalidate();
            base.OnMouseEnter(e);
        }

        protected override void OnMouseLeave(EventArgs e)
        {
            _hover = false;
            Invalidate();
            base.OnMouseLeave(e);
        }

        protected override void OnMouseUp(MouseEventArgs e)
        {
            if (Enabled && e.Button == MouseButtons.Left && ClientRectangle.Contains(e.Location))
            {
                Focus();
                Checked = !Checked;
            }
            base.OnMouseUp(e);
        }

        protected override void OnKeyDown(KeyEventArgs e)
        {
            if (Enabled && (e.KeyCode == Keys.Space || e.KeyCode == Keys.Enter))
            {
                Checked = !Checked;
                e.Handled = true;
            }
            base.OnKeyDown(e);
        }

        protected override void OnEnabledChanged(EventArgs e)
        {
            Invalidate();
            base.OnEnabledChanged(e);
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            base.OnPaint(e);
            Graphics g = e.Graphics;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            float s = Brand.Scale(g);

            if (_hover && Enabled)
            {
                using (GraphicsPath path = Brand.RoundedRect(new Rectangle(0, 0, Width - 1, Height - 1), Brand.S(10, s)))
                using (SolidBrush b = new SolidBrush(Color.FromArgb(248, 250, 252))) g.FillPath(b, path);
            }

            Color titleColor = Enabled ? Brand.Ink : Color.FromArgb(148, 163, 184);
            Color descColor = Enabled ? Brand.Muted : Color.FromArgb(203, 213, 225);
            int textWidth = Width - Brand.S(84, s);
            Rectangle titleRect = new Rectangle(Brand.S(14, s), Brand.S(7, s), textWidth, Brand.S(22, s));
            Rectangle descRect = new Rectangle(Brand.S(14, s), Brand.S(28, s), textWidth, Brand.S(20, s));
            TextRenderer.DrawText(
                g, Title ?? "", _titleFont, titleRect, titleColor,
                TextFormatFlags.Left | TextFormatFlags.VerticalCenter | TextFormatFlags.EndEllipsis | TextFormatFlags.NoPrefix);
            TextRenderer.DrawText(
                g, Description ?? "", _descFont, descRect, descColor,
                TextFormatFlags.Left | TextFormatFlags.VerticalCenter | TextFormatFlags.EndEllipsis | TextFormatFlags.NoPrefix);

            int tw = Brand.S(44, s);
            int th = Brand.S(24, s);
            int tx = Width - tw - Brand.S(16, s);
            int ty = (Height - th) / 2;
            Color trackColor = !Enabled
                ? Color.FromArgb(226, 232, 240)
                : (_checked ? Brand.Blue : Color.FromArgb(203, 213, 225));
            using (GraphicsPath path = Brand.RoundedRect(new Rectangle(tx, ty, tw, th), th / 2))
            using (SolidBrush b = new SolidBrush(trackColor)) g.FillPath(b, path);

            int kd = th - Brand.S(6, s);
            int kx = _checked ? tx + tw - kd - Brand.S(3, s) : tx + Brand.S(3, s);
            int ky = ty + Brand.S(3, s);
            using (SolidBrush b = new SolidBrush(Color.White)) g.FillEllipse(b, kx, ky, kd, kd);
        }
    }

    public enum WindowButtonKind
    {
        Minimize,
        Close
    }

    public class WindowButton : Control
    {
        public WindowButtonKind Kind { get; set; }
        private bool _hover;

        public WindowButton()
        {
            SetStyle(
                ControlStyles.UserPaint | ControlStyles.AllPaintingInWmPaint |
                ControlStyles.OptimizedDoubleBuffer | ControlStyles.ResizeRedraw, true);
            Size = new Size(34, 30);
            Cursor = Cursors.Hand;
            BackColor = Brand.Surface;
        }

        protected override void OnMouseEnter(EventArgs e)
        {
            _hover = true;
            Invalidate();
            base.OnMouseEnter(e);
        }

        protected override void OnMouseLeave(EventArgs e)
        {
            _hover = false;
            Invalidate();
            base.OnMouseLeave(e);
        }

        protected override void OnEnabledChanged(EventArgs e)
        {
            Invalidate();
            base.OnEnabledChanged(e);
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            base.OnPaint(e);
            Graphics g = e.Graphics;
            g.SmoothingMode = SmoothingMode.AntiAlias;

            Color penColor = Enabled ? Color.FromArgb(100, 116, 139) : Color.FromArgb(203, 213, 225);
            if (_hover && Enabled)
            {
                Rectangle hoverRect = new Rectangle(3, 4, Width - 7, Height - 8);
                Color hoverColor = Kind == WindowButtonKind.Close
                    ? Color.FromArgb(225, 29, 72)
                    : Color.FromArgb(226, 232, 240);
                using (GraphicsPath path = Brand.RoundedRect(hoverRect, 7))
                using (SolidBrush b = new SolidBrush(hoverColor)) g.FillPath(b, path);
                penColor = Kind == WindowButtonKind.Close ? Color.White : Color.FromArgb(51, 65, 85);
            }

            using (Pen pen = new Pen(penColor, 1.7f))
            {
                if (Kind == WindowButtonKind.Minimize)
                {
                    int y = Height / 2 + 1;
                    g.DrawLine(pen, Width / 2 - 6, y, Width / 2 + 6, y);
                }
                else
                {
                    int cx = Width / 2;
                    int cy = Height / 2;
                    g.DrawLine(pen, cx - 5, cy - 5, cx + 5, cy + 5);
                    g.DrawLine(pen, cx + 5, cy - 5, cx - 5, cy + 5);
                }
            }
        }
    }

    public class SidebarPanel : Panel
    {
        public SidebarPanel()
        {
            SetStyle(
                ControlStyles.UserPaint | ControlStyles.AllPaintingInWmPaint |
                ControlStyles.OptimizedDoubleBuffer | ControlStyles.ResizeRedraw, true);
            BackColor = Brand.Navy;
            DoubleBuffered = true;
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            base.OnPaint(e);
            Graphics g = e.Graphics;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            g.TextRenderingHint = TextRenderingHint.ClearTypeGridFit;
            g.InterpolationMode = InterpolationMode.HighQualityBicubic;
            float s = Brand.Scale(g);
            Rectangle bounds = ClientRectangle;

            using (LinearGradientBrush bg = new LinearGradientBrush(bounds, Brand.Navy, Brand.Navy2, 90f))
            {
                g.FillRectangle(bg, bounds);
            }
            using (SolidBrush b = new SolidBrush(Color.FromArgb(26, 245, 158, 11)))
            {
                g.FillEllipse(b, Brand.S(-110, s), Brand.S(430, s), Brand.S(280, s), Brand.S(280, s));
            }
            using (SolidBrush b = new SolidBrush(Color.FromArgb(22, 14, 165, 233)))
            {
                g.FillEllipse(b, Brand.S(170, s), Brand.S(-80, s), Brand.S(220, s), Brand.S(220, s));
            }

            int card = Brand.S(152, s);
            int cardX = (Width - card) / 2;
            int cardY = Brand.S(42, s);
            Rectangle cardRect = new Rectangle(cardX, cardY, card, card);
            using (GraphicsPath path = Brand.RoundedRect(cardRect, Brand.S(28, s)))
            {
                using (LinearGradientBrush b = new LinearGradientBrush(
                    cardRect, Color.FromArgb(24, 38, 66), Color.FromArgb(10, 19, 36), 45f))
                {
                    g.FillPath(b, path);
                }
                using (Pen pen = new Pen(Color.FromArgb(42, 62, 100), 1.2f)) g.DrawPath(pen, path);
            }
            if (Brand.Logo != null)
            {
                int inset = Brand.S(15, s);
                g.DrawImage(Brand.Logo, new Rectangle(cardX + inset, cardY + inset, card - inset * 2, card - inset * 2));
            }
            else
            {
                using (Font f = new Font("Segoe UI", 30f, FontStyle.Bold))
                using (SolidBrush b = new SolidBrush(Brand.Amber))
                {
                    StringFormat sf = new StringFormat();
                    sf.Alignment = StringAlignment.Center;
                    sf.LineAlignment = StringAlignment.Center;
                    g.DrawString("SC", f, b, cardRect, sf);
                }
            }

            using (Font f = new Font("Segoe UI", 23f, FontStyle.Bold))
            using (SolidBrush b = new SolidBrush(Color.White))
            {
                g.DrawString("SignalCopilot", f, b, Brand.S(30, s), Brand.S(214, s));
            }
            using (Font f = new Font("Segoe UI", 9f, FontStyle.Bold))
            using (SolidBrush b = new SolidBrush(Brand.Amber2))
            {
                g.DrawString("PLC COMMISSIONING SUITE", f, b, Brand.S(32, s), Brand.S(254, s));
            }
            using (Pen pen = new Pen(Color.FromArgb(48, 148, 163, 184), 1f))
            {
                g.DrawLine(pen, Brand.S(32, s), Brand.S(286, s), Width - Brand.S(32, s), Brand.S(286, s));
            }
            using (Font f = new Font("Segoe UI", 9f))
            using (SolidBrush b = new SolidBrush(Color.FromArgb(203, 213, 225)))
            {
                g.DrawString("Puesta en marcha, I/O Check y\ndiagnóstico de PLCs en planta.", f, b, Brand.S(32, s), Brand.S(300, s));
            }

            string[] features = new string[]
            {
                "I/O Check y Signal Hunter",
                "Diagnóstico ASi / IO-Link / PLC",
                "Servos, variadores y FAT/SAT",
                "Proyectos y datos 100% locales"
            };
            Color[] dots = new Color[]
            {
                Brand.Amber2,
                Brand.Blue,
                Color.FromArgb(74, 222, 128),
                Brand.Amber2
            };
            using (Font f = new Font("Segoe UI", 9f))
            using (SolidBrush textBrush = new SolidBrush(Color.FromArgb(203, 213, 225)))
            {
                for (int i = 0; i < features.Length; i++)
                {
                    int y = Brand.S(352 + i * 36, s);
                    using (SolidBrush dot = new SolidBrush(dots[i]))
                    {
                        g.FillEllipse(dot, Brand.S(33, s), y + Brand.S(6, s), Brand.S(8, s), Brand.S(8, s));
                    }
                    g.DrawString(features[i], f, textBrush, Brand.S(52, s), y);
                }
            }
            using (Font f = new Font("Segoe UI", 8f))
            using (SolidBrush b = new SolidBrush(Color.FromArgb(100, 116, 139)))
            {
                g.DrawString("Windows 10 / 11", f, b, Brand.S(32, s), Height - Brand.S(38, s));
            }
        }
    }

    public class ContentPanel : Panel
    {
        public ContentPanel()
        {
            SetStyle(
                ControlStyles.UserPaint | ControlStyles.AllPaintingInWmPaint |
                ControlStyles.OptimizedDoubleBuffer | ControlStyles.ResizeRedraw, true);
            BackColor = Brand.Surface;
            DoubleBuffered = true;
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            base.OnPaint(e);
            Graphics g = e.Graphics;
            float s = Brand.Scale(g);

            using (Pen pen = new Pen(Brand.Line, 1f))
            {
                g.DrawLine(pen, Brand.S(48, s), Brand.S(506, s), Width - Brand.S(48, s), Brand.S(506, s));
            }

            string version = "v" + AppVersion.Value;
            using (Font f = new Font("Segoe UI", 8.5f, FontStyle.Bold))
            {
                SizeF size = g.MeasureString(version, f);
                int pw = (int)Math.Ceiling(size.Width) + Brand.S(20, s);
                int ph = Brand.S(24, s);
                Rectangle pill = new Rectangle(Width - Brand.S(48, s) - pw, Brand.S(46, s), pw, ph);
                using (GraphicsPath path = Brand.RoundedRect(pill, ph / 2))
                using (SolidBrush b = new SolidBrush(Color.FromArgb(226, 232, 240)))
                {
                    g.FillPath(b, path);
                }
                using (SolidBrush b = new SolidBrush(Color.FromArgb(71, 85, 105)))
                {
                    g.DrawString(version, f, b, pill.X + Brand.S(10, s), pill.Y + Brand.S(4, s));
                }
            }
        }
    }

    public class SuccessPanel : Panel
    {
        private string _path = "";
        private bool _launched;
        public ModernButton OpenButton { get; private set; }
        public ModernButton CloseButton { get; private set; }

        public SuccessPanel(Action openAction, Action closeAction)
        {
            SetStyle(
                ControlStyles.UserPaint | ControlStyles.AllPaintingInWmPaint |
                ControlStyles.OptimizedDoubleBuffer | ControlStyles.ResizeRedraw, true);
            BackColor = Brand.Surface;
            DoubleBuffered = true;

            OpenButton = new ModernButton
            {
                Text = "Abrir SignalCopilot",
                Primary = true,
                Size = new Size(210, 46),
                Location = new Point(256, 516)
            };
            CloseButton = new ModernButton
            {
                Text = "Finalizar",
                Primary = false,
                Size = new Size(110, 46),
                Location = new Point(134, 516)
            };
            OpenButton.Click += delegate { openAction(); };
            CloseButton.Click += delegate { closeAction(); };
            Controls.Add(CloseButton);
            Controls.Add(OpenButton);
        }

        public void SetState(string path, bool launched)
        {
            _path = path ?? "";
            _launched = launched;
            float s;
            using (Graphics g = CreateGraphics()) s = Brand.Scale(g);
            if (_launched)
            {
                OpenButton.Visible = false;
                CloseButton.Text = "Cerrar";
                CloseButton.Size = new Size(Brand.S(150, s), Brand.S(46, s));
                CloseButton.Location = new Point((Width - CloseButton.Width) / 2, Brand.S(516, s));
            }
            else
            {
                OpenButton.Visible = true;
                CloseButton.Text = "Finalizar";
                CloseButton.Size = new Size(Brand.S(110, s), Brand.S(46, s));
                CloseButton.Location = new Point(Brand.S(134, s), Brand.S(516, s));
                OpenButton.Size = new Size(Brand.S(210, s), Brand.S(46, s));
                OpenButton.Location = new Point(Brand.S(256, s), Brand.S(516, s));
            }
            Invalidate();
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            base.OnPaint(e);
            Graphics g = e.Graphics;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            g.TextRenderingHint = TextRenderingHint.ClearTypeGridFit;
            float s = Brand.Scale(g);

            int diameter = Brand.S(94, s);
            int cx = (Width - diameter) / 2;
            int cy = Brand.S(112, s);
            using (SolidBrush b = new SolidBrush(Color.FromArgb(220, 252, 231))) g.FillEllipse(b, cx, cy, diameter, diameter);
            using (Pen ring = new Pen(Color.FromArgb(187, 247, 208), Brand.S(2, s))) g.DrawEllipse(ring, cx, cy, diameter, diameter);
            using (Pen check = new Pen(Brand.Green, Brand.S(7, s)))
            {
                check.StartCap = LineCap.Round;
                check.EndCap = LineCap.Round;
                check.LineJoin = LineJoin.Round;
                PointF[] pts = new PointF[]
                {
                    new PointF(cx + diameter * 0.27f, cy + diameter * 0.52f),
                    new PointF(cx + diameter * 0.44f, cy + diameter * 0.69f),
                    new PointF(cx + diameter * 0.76f, cy + diameter * 0.35f)
                };
                g.DrawLines(check, pts);
            }

            StringFormat centered = new StringFormat();
            centered.Alignment = StringAlignment.Center;
            centered.LineAlignment = StringAlignment.Center;
            using (Font f = new Font("Segoe UI", 20f, FontStyle.Bold))
            using (SolidBrush b = new SolidBrush(Brand.Ink))
            {
                g.DrawString("¡Instalación completada!", f, b, new RectangleF(0, Brand.S(232, s), Width, Brand.S(42, s)), centered);
            }
            using (Font f = new Font("Segoe UI", 9.5f))
            using (SolidBrush b = new SolidBrush(Brand.Muted))
            {
                g.DrawString("SignalCopilot está listo para usarse.", f, b, new RectangleF(0, Brand.S(276, s), Width, Brand.S(24, s)), centered);
            }
            using (Font f = new Font("Segoe UI", 8.5f))
            using (SolidBrush b = new SolidBrush(Brand.Muted))
            {
                g.DrawString("Instalado en:", f, b, new RectangleF(0, Brand.S(316, s), Width, Brand.S(20, s)), centered);
            }

            Rectangle card = new Rectangle(Brand.S(70, s), Brand.S(342, s), Width - Brand.S(140, s), Brand.S(58, s));
            using (GraphicsPath path = Brand.RoundedRect(card, Brand.S(12, s)))
            using (SolidBrush b = new SolidBrush(Color.FromArgb(241, 245, 249)))
            {
                g.FillPath(b, path);
            }
            using (Font f = new Font("Consolas", 9f))
            using (SolidBrush b = new SolidBrush(Color.FromArgb(51, 65, 85)))
            {
                StringFormat pathFormat = new StringFormat();
                pathFormat.Alignment = StringAlignment.Center;
                pathFormat.LineAlignment = StringAlignment.Center;
                pathFormat.Trimming = StringTrimming.EllipsisPath;
                pathFormat.FormatFlags = StringFormatFlags.NoWrap;
                g.DrawString(_path, f, b, card, pathFormat);
            }
            using (Font f = new Font("Segoe UI", 8.5f))
            using (SolidBrush b = new SolidBrush(Color.FromArgb(148, 163, 184)))
            {
                g.DrawString(
                    "También puedes abrir SignalCopilot desde el acceso directo o el Menú Inicio.",
                    f, b, new RectangleF(0, Brand.S(430, s), Width, Brand.S(24, s)), centered);
            }
        }
    }

    public class InstallerForm : Form
    {
        private TextBox _pathBox;
        private OptionRow _chkDesktop;
        private OptionRow _chkStartMenu;
        private OptionRow _chkLaunch;
        private ModernProgressBar _progress;
        private Label _statusLabel;
        private Label _errorLabel;
        private Label _percentLabel;
        private ModernButton _installBtn;
        private ModernButton _browseBtn;
        private ModernButton _cancelBtn;
        private WindowButton _minBtn;
        private WindowButton _closeBtn;
        private SidebarPanel _sidebar;
        private ContentPanel _contentPanel;
        private SuccessPanel _successPanel;
        private string _lastExePath = "";
        private bool _installing;

        private const string Repo = "urtziDV/SignalCopilot";
        private const string AssetName = "SignalCopilot-win64.zip";
        private static readonly string InstallLogPath = Path.Combine(Path.GetTempPath(), "SignalCopilot-install.log");

        private static void Log(string message)
        {
            try
            {
                File.AppendAllText(
                    InstallLogPath,
                    DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss") + "  " + message + Environment.NewLine);
            }
            catch { }
        }

        private static int RunProcess(string exe, string args, string workDir, string label, out string output, int timeoutMs)
        {
            StringBuilder sb = new StringBuilder();
            try
            {
                ProcessStartInfo psi = new ProcessStartInfo(exe, args);
                psi.WorkingDirectory = string.IsNullOrEmpty(workDir) ? Environment.CurrentDirectory : workDir;
                psi.UseShellExecute = false;
                psi.CreateNoWindow = true;
                psi.RedirectStandardOutput = true;
                psi.RedirectStandardError = true;
                using (Process process = new Process())
                {
                    process.StartInfo = psi;
                    process.OutputDataReceived += delegate(object sender, DataReceivedEventArgs e)
                    {
                        if (e.Data != null) sb.AppendLine(e.Data);
                    };
                    process.ErrorDataReceived += delegate(object sender, DataReceivedEventArgs e)
                    {
                        if (e.Data != null) sb.AppendLine(e.Data);
                    };
                    process.Start();
                    process.BeginOutputReadLine();
                    process.BeginErrorReadLine();
                    if (timeoutMs > 0)
                    {
                        if (!process.WaitForExit(timeoutMs))
                        {
                            try { process.Kill(); } catch { }
                            output = sb.ToString();
                            Log(label + " -> TIMEOUT");
                            return -1;
                        }
                    }
                    else
                    {
                        process.WaitForExit();
                    }
                    process.WaitForExit();
                    output = sb.ToString();
                    Log(label + " -> exit " + process.ExitCode);
                    if (output.Length > 0) Log(output.Trim());
                    return process.ExitCode;
                }
            }
            catch (Exception ex)
            {
                output = ex.Message;
                Log(label + " -> EXCEPTION " + ex.Message);
                return -2;
            }
        }

        private static string LastLine(string text)
        {
            if (string.IsNullOrEmpty(text)) return "";
            string[] lines = text.Split(new char[] { '\r', '\n' }, StringSplitOptions.RemoveEmptyEntries);
            if (lines.Length == 0) return "";
            string last = lines[lines.Length - 1].Trim();
            if (last.Length > 300) last = last.Substring(last.Length - 300);
            return last;
        }

        private static bool IsUsablePython(string exe, out string version)
        {
            version = "";
            string output;
            int code = RunProcess(
                exe,
                "-c \"import sys;print(sys.version.split()[0]);sys.exit(0 if sys.version_info>=(3,11) else 3)\"",
                "",
                "Python " + exe,
                out output,
                15000);
            if (code == 0)
            {
                version = (output ?? "").Trim();
                return true;
            }
            return false;
        }

        private static void AddPythonCandidate(List<string> candidates, HashSet<string> seen, string path)
        {
            if (string.IsNullOrEmpty(path)) return;
            string full;
            try { full = Path.GetFullPath(path); } catch { return; }
            if (seen.Contains(full)) return;
            if (File.Exists(full))
            {
                seen.Add(full);
                candidates.Add(full);
            }
        }

        private static string FindPython(out string version)
        {
            List<string> candidates = new List<string>();
            HashSet<string> seen = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            string local = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);

            // Current user Store alias first (avoids broken PATH entries from other profiles).
            AddPythonCandidate(candidates, seen, Path.Combine(local, @"Microsoft\WindowsApps\python.exe"));

            string localPrograms = Path.Combine(local, @"Programs\Python");
            if (Directory.Exists(localPrograms))
            {
                try
                {
                    string[] dirs = Directory.GetDirectories(localPrograms);
                    Array.Sort(dirs, StringComparer.OrdinalIgnoreCase);
                    Array.Reverse(dirs);
                    foreach (string d in dirs) AddPythonCandidate(candidates, seen, Path.Combine(d, "python.exe"));
                }
                catch { }
            }

            string[] roots = new string[]
            {
                Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles),
                Environment.GetFolderPath(Environment.SpecialFolder.ProgramFilesX86),
                "C:\\"
            };
            foreach (string root in roots)
            {
                if (string.IsNullOrEmpty(root) || !Directory.Exists(root)) continue;
                try
                {
                    foreach (string d in Directory.GetDirectories(root, "Python3*"))
                        AddPythonCandidate(candidates, seen, Path.Combine(d, "python.exe"));
                }
                catch { }
            }

            string pathEnv = Environment.GetEnvironmentVariable("PATH") ?? "";
            foreach (string part in pathEnv.Split(';'))
            {
                string dir = (part ?? "").Trim().Trim('"');
                if (dir.Length == 0) continue;
                AddPythonCandidate(candidates, seen, Path.Combine(dir, "python.exe"));
            }

            foreach (string candidate in candidates)
            {
                string foundVersion;
                if (IsUsablePython(candidate, out foundVersion))
                {
                    version = foundVersion;
                    Log("Python válido: " + candidate + " (" + foundVersion + ")");
                    return candidate;
                }
                Log("Python descartado: " + candidate);
            }
            version = "";
            return null;
        }

        [DllImport("user32.dll")]
        private static extern bool ReleaseCapture();

        [DllImport("user32.dll")]
        private static extern IntPtr SendMessage(IntPtr hWnd, int msg, int wParam, int lParam);

        public InstallerForm()
        {
            Text = "Instalador de SignalCopilot";
            try { Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath); } catch { }
            AutoScaleMode = AutoScaleMode.Dpi;
            AutoScaleDimensions = new SizeF(96f, 96f);
            FormBorderStyle = FormBorderStyle.None;
            MaximizeBox = false;
            MinimizeBox = true;
            StartPosition = FormStartPosition.CenterScreen;
            BackColor = Brand.Navy;
            ForeColor = Brand.Ink;
            Font = new Font("Segoe UI", 9.5f);
            DoubleBuffered = true;
            KeyPreview = true;
            ClientSize = new Size(900, 600);

            InitializeUi();
            UpdateRegion();
        }

        private void InitializeUi()
        {
            _sidebar = new SidebarPanel();
            _sidebar.Location = new Point(0, 0);
            _sidebar.Size = new Size(300, 600);
            Controls.Add(_sidebar);
            AttachDrag(_sidebar);

            _contentPanel = new ContentPanel();
            _contentPanel.Location = new Point(300, 0);
            _contentPanel.Size = new Size(600, 600);
            Controls.Add(_contentPanel);
            AttachDrag(_contentPanel);

            Label titleLabel = new Label
            {
                Text = "Instalar SignalCopilot",
                Font = new Font("Segoe UI", 20f, FontStyle.Bold),
                ForeColor = Brand.Ink,
                BackColor = Brand.Surface,
                Location = new Point(48, 44),
                Size = new Size(420, 38)
            };
            _contentPanel.Controls.Add(titleLabel);
            AttachDrag(titleLabel);

            Label subtitleLabel = new Label
            {
                Text = "Configura la instalación en tu equipo.\r\nNo requiere permisos de administrador.",
                Font = new Font("Segoe UI", 9.5f),
                ForeColor = Brand.Muted,
                BackColor = Brand.Surface,
                Location = new Point(50, 84),
                Size = new Size(460, 42)
            };
            _contentPanel.Controls.Add(subtitleLabel);
            AttachDrag(subtitleLabel);

            Label folderCaption = new Label
            {
                Text = "CARPETA DE INSTALACIÓN",
                Font = new Font("Segoe UI", 8f, FontStyle.Bold),
                ForeColor = Brand.Muted,
                BackColor = Brand.Surface,
                Location = new Point(50, 134),
                Size = new Size(240, 18)
            };
            _contentPanel.Controls.Add(folderCaption);

            RoundedPanel folderCard = new RoundedPanel
            {
                Location = new Point(48, 158),
                Size = new Size(392, 46),
                CornerRadius = 10,
                FillColor = Color.White,
                BorderColor = Color.FromArgb(203, 213, 225)
            };
            _pathBox = new TextBox
            {
                Text = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "SignalCopilot"),
                Location = new Point(14, 12),
                Size = new Size(362, 24),
                BorderStyle = BorderStyle.None,
                BackColor = Color.White,
                ForeColor = Brand.Ink,
                Font = new Font("Segoe UI", 10f)
            };
            folderCard.Controls.Add(_pathBox);
            _contentPanel.Controls.Add(folderCard);

            _browseBtn = new ModernButton
            {
                Text = "Examinar…",
                Primary = false,
                Location = new Point(448, 158),
                Size = new Size(104, 46)
            };
            _browseBtn.Click += delegate
            {
                using (FolderBrowserDialog dlg = new FolderBrowserDialog())
                {
                    dlg.Description = "Selecciona la carpeta de instalación de SignalCopilot";
                    dlg.SelectedPath = _pathBox.Text;
                    if (dlg.ShowDialog(this) == DialogResult.OK) _pathBox.Text = dlg.SelectedPath;
                }
            };
            _contentPanel.Controls.Add(_browseBtn);

            Label hintLabel = new Label
            {
                Text = "Se conservan backend\\data\\ y tus proyectos al actualizar.",
                Font = new Font("Segoe UI", 8.5f),
                ForeColor = Color.FromArgb(2, 132, 199),
                BackColor = Brand.Surface,
                Location = new Point(50, 210),
                Size = new Size(420, 20)
            };
            _contentPanel.Controls.Add(hintLabel);

            RoundedPanel optionsCard = new RoundedPanel
            {
                Location = new Point(48, 238),
                Size = new Size(504, 176),
                CornerRadius = 16,
                FillColor = Color.White,
                BorderColor = Brand.Line
            };
            _chkDesktop = new OptionRow
            {
                Title = "Acceso directo en el Escritorio",
                Description = "Crea un icono para abrir SignalCopilot desde el escritorio.",
                Checked = true,
                Location = new Point(6, 4),
                Size = new Size(492, 56)
            };
            _chkStartMenu = new OptionRow
            {
                Title = "Acceso directo en el Menú Inicio",
                Description = "Añade SignalCopilot a tus aplicaciones.",
                Checked = true,
                Location = new Point(6, 60),
                Size = new Size(492, 56)
            };
            _chkLaunch = new OptionRow
            {
                Title = "Iniciar al terminar la instalación",
                Description = "Abre la aplicación automáticamente al finalizar.",
                Checked = true,
                Location = new Point(6, 116),
                Size = new Size(492, 56)
            };
            optionsCard.Controls.Add(_chkDesktop);
            optionsCard.Controls.Add(_chkStartMenu);
            optionsCard.Controls.Add(_chkLaunch);
            _contentPanel.Controls.Add(optionsCard);

            _statusLabel = new Label
            {
                Text = "Listo para instalar.",
                Font = new Font("Segoe UI", 9f),
                ForeColor = Color.FromArgb(51, 65, 85),
                BackColor = Brand.Surface,
                Location = new Point(50, 430),
                Size = new Size(420, 22)
            };
            _contentPanel.Controls.Add(_statusLabel);

            _percentLabel = new Label
            {
                Text = "0%",
                Font = new Font("Segoe UI", 9f, FontStyle.Bold),
                ForeColor = Brand.Ink,
                BackColor = Brand.Surface,
                TextAlign = ContentAlignment.MiddleRight,
                Location = new Point(492, 430),
                Size = new Size(60, 22)
            };
            _contentPanel.Controls.Add(_percentLabel);

            _progress = new ModernProgressBar
            {
                Location = new Point(48, 458),
                Size = new Size(504, 12),
                Value = 0
            };
            _contentPanel.Controls.Add(_progress);

            _errorLabel = new Label
            {
                Text = "",
                Font = new Font("Segoe UI", 8.5f),
                ForeColor = Color.FromArgb(220, 38, 38),
                BackColor = Brand.Surface,
                Location = new Point(50, 476),
                Size = new Size(504, 26),
                AutoEllipsis = true
            };
            _contentPanel.Controls.Add(_errorLabel);

            Label footerNote = new Label
            {
                Text = "© 2026 urtziDV · SignalCopilot",
                Font = new Font("Segoe UI", 8f),
                ForeColor = Color.FromArgb(148, 163, 184),
                BackColor = Brand.Surface,
                Location = new Point(50, 540),
                Size = new Size(210, 18)
            };
            _contentPanel.Controls.Add(footerNote);

            _cancelBtn = new ModernButton
            {
                Text = "Cancelar",
                Primary = false,
                Location = new Point(240, 522),
                Size = new Size(100, 46)
            };
            _cancelBtn.Click += delegate { RequestClose(); };
            _contentPanel.Controls.Add(_cancelBtn);

            _installBtn = new ModernButton
            {
                Text = "Instalar SignalCopilot",
                Primary = true,
                Location = new Point(352, 522),
                Size = new Size(200, 46)
            };
            _installBtn.Click += delegate { StartInstall(); };
            _contentPanel.Controls.Add(_installBtn);

            _successPanel = new SuccessPanel(
                delegate
                {
                    try
                    {
                        if (!string.IsNullOrEmpty(_lastExePath) && File.Exists(_lastExePath))
                        {
                            Process.Start(new ProcessStartInfo(_lastExePath)
                            {
                                WorkingDirectory = Path.GetDirectoryName(_lastExePath),
                                UseShellExecute = true
                            });
                        }
                    }
                    catch { }
                },
                delegate { Close(); });
            _successPanel.Location = new Point(0, 0);
            _successPanel.Size = new Size(600, 600);
            _successPanel.Visible = false;
            _contentPanel.Controls.Add(_successPanel);

            _minBtn = new WindowButton { Kind = WindowButtonKind.Minimize, Location = new Point(826, 12) };
            _minBtn.Click += delegate { WindowState = FormWindowState.Minimized; };
            Controls.Add(_minBtn);
            _minBtn.BringToFront();

            _closeBtn = new WindowButton { Kind = WindowButtonKind.Close, Location = new Point(862, 12) };
            _closeBtn.Click += delegate { RequestClose(); };
            Controls.Add(_closeBtn);
            _closeBtn.BringToFront();
        }

        private void AttachDrag(Control control)
        {
            control.MouseDown += delegate(object sender, MouseEventArgs e)
            {
                if (e.Button == MouseButtons.Left)
                {
                    ReleaseCapture();
                    SendMessage(Handle, 0xA1, 0x2, 0);
                }
            };
        }

        private void UpdateRegion()
        {
            if (Width <= 0 || Height <= 0) return;
            using (GraphicsPath path = Brand.RoundedRect(new Rectangle(0, 0, Width, Height), 16))
            {
                Region = new Region(path);
            }
        }

        protected override void OnResize(EventArgs e)
        {
            base.OnResize(e);
            UpdateRegion();
        }

        protected override void OnShown(EventArgs e)
        {
            base.OnShown(e);
            _installBtn.Focus();
        }

        protected override void OnKeyDown(KeyEventArgs e)
        {
            if (e.KeyCode == Keys.Escape)
            {
                RequestClose();
                e.Handled = true;
            }
            base.OnKeyDown(e);
        }

        private void RequestClose()
        {
            if (_installing) return;
            Close();
        }

        private void StartInstall()
        {
            if (_installing) return;
            string targetDir = _pathBox.Text.Trim();
            if (string.IsNullOrEmpty(targetDir))
            {
                ShowInlineError("Indica una carpeta de instalación válida.");
                return;
            }
            try
            {
                targetDir = Path.GetFullPath(targetDir);
            }
            catch
            {
                ShowInlineError("La ruta de instalación no es válida.");
                return;
            }
            _pathBox.Text = targetDir;

            try { File.WriteAllText(InstallLogPath, ""); } catch { }
            Log("Instalación iniciada en: " + targetDir);
            _installing = true;
            _errorLabel.Text = "";
            _statusLabel.ForeColor = Color.FromArgb(51, 65, 85);
            _statusLabel.Text = "Preparando la instalación...";
            _percentLabel.Text = "0%";
            _progress.Value = 0;
            _installBtn.Enabled = false;
            _installBtn.Text = "Instalando…";
            _browseBtn.Enabled = false;
            _pathBox.Enabled = false;
            _chkDesktop.Enabled = false;
            _chkStartMenu.Enabled = false;
            _chkLaunch.Enabled = false;
            _cancelBtn.Enabled = false;
            _closeBtn.Enabled = false;

            bool desktop = _chkDesktop.Checked;
            bool startMenu = _chkStartMenu.Checked;
            bool launch = _chkLaunch.Checked;
            Thread worker = new Thread(delegate() { RunInstall(targetDir, desktop, startMenu, launch); });
            worker.IsBackground = true;
            worker.Start();
        }

        private bool ConfirmFromWorker(string message, string title)
        {
            if (InvokeRequired)
            {
                bool answer = false;
                Invoke(new Action(delegate
                {
                    answer = MessageBox.Show(this, message, title, MessageBoxButtons.YesNo, MessageBoxIcon.Question) == DialogResult.Yes;
                }));
                return answer;
            }
            return MessageBox.Show(this, message, title, MessageBoxButtons.YesNo, MessageBoxIcon.Question) == DialogResult.Yes;
        }

        private bool StopRunningApp(string targetDir)
        {
            List<Process> targets = new List<Process>();
            foreach (Process p in Process.GetProcessesByName("SignalCopilot"))
            {
                targets.Add(p);
            }
            foreach (string procName in new string[] { "python", "pythonw" })
            {
                foreach (Process p in Process.GetProcessesByName(procName))
                {
                    try
                    {
                        string exe = p.MainModule.FileName;
                        if (!string.IsNullOrEmpty(exe) && exe.StartsWith(targetDir, StringComparison.OrdinalIgnoreCase))
                            targets.Add(p);
                    }
                    catch { }
                }
            }
            if (targets.Count == 0) return true;

            if (!ConfirmFromWorker(
                "SignalCopilot está en ejecución. Para actualizar hay que cerrarlo.\n\n¿Cerrar SignalCopilot y continuar con la instalación?",
                "SignalCopilot — Aplicación en ejecución"))
                return false;

            foreach (Process p in targets)
            {
                try
                {
                    p.Kill();
                    if (!p.WaitForExit(5000)) Log("No se pudo esperar al cierre de " + p.ProcessName);
                }
                catch (Exception ex)
                {
                    Log("No se pudo cerrar " + p.ProcessName + ": " + ex.Message);
                }
            }
            Thread.Sleep(800);
            // If a launcher/backend survived, report it instead of failing later with "access denied".
            foreach (Process p in Process.GetProcessesByName("SignalCopilot"))
            {
                try
                {
                    string exe = p.MainModule.FileName;
                    if (!string.IsNullOrEmpty(exe) && exe.StartsWith(targetDir, StringComparison.OrdinalIgnoreCase))
                    {
                        Log("SignalCopilot sigue en ejecución después de intentar cerrarlo");
                        return false;
                    }
                }
                catch { }
            }
            return true;
        }

        private string EnsurePythonInstalled(out string version)
        {
            string pythonExe = FindPython(out version);
            if (!string.IsNullOrEmpty(pythonExe)) return pythonExe;

            if (!ConfirmFromWorker(
                "No se encontró Python 3.11 o superior en este equipo.\n\n" +
                "¿Quieres descargar e instalar Python 3.12 automáticamente? (requiere conexión a internet, ~25 MB)",
                "SignalCopilot — Falta Python"))
                return null;

            string installer = Path.Combine(Path.GetTempPath(), "python-3.12.8-amd64.exe");
            try
            {
                SetProgress("Descargando Python 3.12 desde python.org...", 63);
                using (WebClient wc = new WebClient())
                {
                    wc.Headers.Add("User-Agent", "SignalCopilot-Setup");
                    wc.DownloadFile("https://www.python.org/ftp/python/3.12.8/python-3.12.8-amd64.exe", installer);
                }
                SetProgress("Instalando Python 3.12 (puede tardar un minuto)...", 67);
                string outText;
                int code = RunProcess(
                    installer,
                    "/quiet InstallAllUsers=0 PrependPath=0 Include_pip=1 Include_launcher=0",
                    "",
                    "Instalar Python 3.12",
                    out outText,
                    0);
                Log("Instalador de Python -> exit " + code);
                if (code != 0) Log("Salida instalador Python: " + LastLine(outText));
            }
            catch (Exception ex)
            {
                Log("Error descargando/instalando Python: " + ex.Message);
            }
            finally
            {
                try { if (File.Exists(installer)) File.Delete(installer); } catch { }
            }
            pythonExe = FindPython(out version);
            return pythonExe;
        }

        private void SetProgress(string message, int percent)
        {
            if (InvokeRequired)
            {
                BeginInvoke(new Action(delegate { SetProgress(message, percent); }));
                return;
            }
            _statusLabel.Text = message;
            _progress.Value = percent;
            _percentLabel.Text = percent + "%";
        }

        private void ShowInlineError(string message)
        {
            if (InvokeRequired)
            {
                BeginInvoke(new Action(delegate { ShowInlineError(message); }));
                return;
            }
            _installing = false;
            _errorLabel.Text = message;
            _statusLabel.ForeColor = Color.FromArgb(220, 38, 38);
            _statusLabel.Text = "No se pudo completar la instalación.";
            _installBtn.Enabled = true;
            _installBtn.Text = "Reintentar instalación";
            _browseBtn.Enabled = true;
            _pathBox.Enabled = true;
            _chkDesktop.Enabled = true;
            _chkStartMenu.Enabled = true;
            _chkLaunch.Enabled = true;
            _cancelBtn.Enabled = true;
            _closeBtn.Enabled = true;

            string detail = message ?? "";
            if (detail.Length > 800) detail = detail.Substring(0, 800) + "…";
            MessageBox.Show(
                this,
                detail + "\n\nSe ha guardado el detalle completo en:\n" + InstallLogPath,
                "SignalCopilot — Error de instalación",
                MessageBoxButtons.OK,
                MessageBoxIcon.Error);
        }

        private void ShowSuccess(string targetDir, string exePath, bool launched)
        {
            if (InvokeRequired)
            {
                BeginInvoke(new Action(delegate { ShowSuccess(targetDir, exePath, launched); }));
                return;
            }
            _installing = false;
            _lastExePath = exePath;
            foreach (Control control in _contentPanel.Controls)
            {
                if (control != _successPanel) control.Visible = false;
            }
            _successPanel.SetState(targetDir, launched);
            _successPanel.Visible = true;
            _successPanel.BringToFront();
        }

        private string ResolveZipPackage(out bool isTemp)
        {
            isTemp = false;
            string beside = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, AssetName);
            if (File.Exists(beside)) return beside;

            // Single-file installer: package embedded inside this executable (offline).
            using (Stream embedded = Assembly.GetExecutingAssembly().GetManifestResourceStream("SignalCopilot.package.zip"))
            {
                if (embedded != null)
                {
                    string tempEmbedded = Path.Combine(
                        Path.GetTempPath(), "SignalCopilot-setup-embedded-" + Guid.NewGuid().ToString("N") + ".zip");
                    using (FileStream fs = new FileStream(tempEmbedded, FileMode.Create, FileAccess.Write))
                    {
                        embedded.CopyTo(fs);
                    }
                    isTemp = true;
                    return tempEmbedded;
                }
            }

            ServicePointManager.SecurityProtocol = (SecurityProtocolType)3072; // TLS 1.2
            SetProgress("Consultando la última versión en GitHub Releases...", 10);
            string apiUrl = "https://api.github.com/repos/" + Repo + "/releases/latest";
            HttpWebRequest req = (HttpWebRequest)WebRequest.Create(apiUrl);
            req.UserAgent = "SignalCopilot-Setup";
            req.Accept = "application/vnd.github+json";

            string json;
            using (HttpWebResponse resp = (HttpWebResponse)req.GetResponse())
            using (StreamReader sr = new StreamReader(resp.GetResponseStream()))
            {
                json = sr.ReadToEnd();
            }

            JavaScriptSerializer ser = new JavaScriptSerializer();
            Dictionary<string, object> data = ser.Deserialize<Dictionary<string, object>>(json);
            string dlUrl = null;
            if (data.ContainsKey("assets"))
            {
                System.Collections.ArrayList assets = data["assets"] as System.Collections.ArrayList;
                if (assets != null)
                {
                    foreach (object item in assets)
                    {
                        Dictionary<string, object> a = item as Dictionary<string, object>;
                        if (a == null) continue;
                        string name = a.ContainsKey("name") ? Convert.ToString(a["name"]) : "";
                        if (name.Equals(AssetName, StringComparison.OrdinalIgnoreCase))
                        {
                            dlUrl = Convert.ToString(a["browser_download_url"]);
                            break;
                        }
                    }
                }
            }
            if (string.IsNullOrEmpty(dlUrl) && data.ContainsKey("zipball_url"))
                dlUrl = Convert.ToString(data["zipball_url"]);

            if (string.IsNullOrEmpty(dlUrl))
                throw new Exception("No se encontró el paquete descargable en GitHub Releases.");

            string tempZip = Path.Combine(Path.GetTempPath(), "SignalCopilot-setup-pkg.zip");
            SetProgress("Descargando SignalCopilot desde GitHub...", 20);
            using (WebClient wc = new WebClient())
            {
                wc.Headers.Add("User-Agent", "SignalCopilot-Setup");
                wc.DownloadFile(dlUrl, tempZip);
            }
            isTemp = true;
            return tempZip;
        }

        private static void CopyDirRecursive(string src, string dst)
        {
            Directory.CreateDirectory(dst);
            foreach (string file in Directory.GetFiles(src))
            {
                string destFile = Path.Combine(dst, Path.GetFileName(file));
                File.Copy(file, destFile, true);
            }
            foreach (string dir in Directory.GetDirectories(src))
            {
                string name = Path.GetFileName(dir);
                CopyDirRecursive(dir, Path.Combine(dst, name));
            }
        }

        private static void CreateShortcut(string lnkPath, string targetExe, string workDir)
        {
            Type shellType = Type.GetTypeFromProgID("WScript.Shell");
            dynamic shell = Activator.CreateInstance(shellType);
            dynamic shortcut = shell.CreateShortcut(lnkPath);
            shortcut.TargetPath = targetExe;
            shortcut.WorkingDirectory = workDir;
            shortcut.IconLocation = targetExe + ",0";
            shortcut.Description = "SignalCopilot — PLC Commissioning & I/O Check";
            shortcut.Save();
        }

        private static void WriteUninstallEntry(string targetDir)
        {
            using (RegistryKey key = Registry.CurrentUser.CreateSubKey(@"Software\Microsoft\Windows\CurrentVersion\Uninstall\SignalCopilot"))
            {
                key.SetValue("DisplayName", "SignalCopilot");
                key.SetValue("Publisher", "urtziDV");
                key.SetValue("InstallLocation", targetDir);
                key.SetValue("DisplayIcon", Path.Combine(targetDir, "SignalCopilot.exe") + ",0");
                key.SetValue("DisplayVersion", AppVersion.Value);
                key.SetValue("NoModify", 1);
                key.SetValue("NoRepair", 1);
                key.SetValue("UninstallString", "cmd.exe /c rmdir /s /q \"" + targetDir + "\"");
            }
        }

        private void RunInstall(string targetDir, bool desktop, bool startMenu, bool launch)
        {
            string tempZip = null;
            bool isTemp = false;
            string extractDir = Path.Combine(Path.GetTempPath(), "SignalCopilot-extract-" + Guid.NewGuid().ToString("N"));
            try
            {
                tempZip = ResolveZipPackage(out isTemp);

                SetProgress("Comprobando procesos en ejecución...", 32);
                if (!StopRunningApp(targetDir))
                {
                    throw new Exception("No se pudo cerrar SignalCopilot (sigue en ejecución). Ciérralo manualmente y reintenta la instalación.");
                }

                SetProgress("Extrayendo archivos...", 38);
                ZipFile.ExtractToDirectory(tempZip, extractDir);

                string sourceDir = extractDir;
                if (!Directory.Exists(Path.Combine(sourceDir, "backend", "app")))
                {
                    string[] subs = Directory.GetDirectories(extractDir);
                    if (subs.Length > 0 && Directory.Exists(Path.Combine(subs[0], "backend", "app")))
                        sourceDir = subs[0];
                }

                SetProgress("Instalando archivos en " + targetDir + "...", 55);
                Directory.CreateDirectory(targetDir);
                string[] dirs = { @"backend\app", @"backend\samples", @"frontend\dist", "scripts", "docs" };
                foreach (string d in dirs)
                {
                    string s = Path.Combine(sourceDir, d);
                    if (Directory.Exists(s))
                        CopyDirRecursive(s, Path.Combine(targetDir, d));
                }
                string[] files = { @"backend\requirements.txt", @"backend\pyproject.toml", "SignalCopilot.exe", "README.md" };
                foreach (string f in files)
                {
                    string s = Path.Combine(sourceDir, f);
                    if (File.Exists(s))
                    {
                        string dst = Path.Combine(targetDir, f);
                        Directory.CreateDirectory(Path.GetDirectoryName(dst));
                        File.Copy(s, dst, true);
                    }
                }

                string venvDir = Path.Combine(targetDir, "backend", ".venv");
                string venvPython = Path.Combine(venvDir, "Scripts", "python.exe");
                bool venvReady = false;
                if (File.Exists(venvPython))
                {
                    string existingOut;
                    if (RunProcess(venvPython, "--version", targetDir, "Comprobar entorno Python", out existingOut, 15000) == 0)
                        venvReady = true;
                }
                if (!venvReady)
                {
                    SetProgress("Localizando Python 3.11+...", 63);
                    string pythonVersion;
                    string pythonExe = EnsurePythonInstalled(out pythonVersion);
                    if (string.IsNullOrEmpty(pythonExe))
                    {
                        throw new Exception(
                            "No se encontró Python 3.11 o superior en este equipo y no se pudo instalar automáticamente. " +
                            "Instálalo desde https://www.python.org/downloads/ (marca 'Add python.exe to PATH') " +
                            "y vuelve a ejecutar el instalador.");
                    }
                    if (Directory.Exists(venvDir))
                    {
                        try
                        {
                            Directory.Delete(venvDir, true);
                            Log("Entorno Python anterior eliminado");
                        }
                        catch (Exception ex)
                        {
                            Log("No se pudo eliminar el entorno anterior: " + ex.Message);
                        }
                    }
                    SetProgress("Creando entorno Python (puede tardar 1-2 min)...", 70);
                    string venvOut;
                    int venvCode = RunProcess(
                        pythonExe, "-m venv backend\\.venv", targetDir, "Crear entorno Python", out venvOut, 0);
                    if (venvCode != 0 || !File.Exists(venvPython))
                    {
                        throw new Exception(
                            "No se pudo crear el entorno Python con " + pythonExe +
                            " (código " + venvCode + "). " + LastLine(venvOut));
                    }
                    venvReady = true;
                }

                if (venvReady)
                {
                    SetProgress("Instalando dependencias Python y drivers PLC...", 84);
                    string pipOut;
                    int pipCode = RunProcess(
                        venvPython,
                        "-m pip install --quiet -r backend\\requirements.txt asyncua python-snap7 pycomm3",
                        targetDir,
                        "Instalar dependencias Python",
                        out pipOut,
                        0);
                    if (pipCode != 0)
                    {
                        throw new Exception(
                            "No se pudieron instalar las dependencias Python (código " + pipCode + "). " +
                            LastLine(pipOut));
                    }
                }

                SetProgress("Creando accesos directos...", 94);
                string exePath = Path.Combine(targetDir, "SignalCopilot.exe");
                if (File.Exists(exePath))
                {
                    if (desktop)
                        CreateShortcut(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Desktop), "SignalCopilot.lnk"), exePath, targetDir);
                    if (startMenu)
                        CreateShortcut(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Programs), "SignalCopilot.lnk"), exePath, targetDir);
                }

                WriteUninstallEntry(targetDir);
                SetProgress("¡Instalación completada!", 100);

                bool launched = false;
                if (launch && File.Exists(exePath))
                {
                    try
                    {
                        Process.Start(new ProcessStartInfo(exePath) { WorkingDirectory = targetDir, UseShellExecute = true });
                        launched = true;
                    }
                    catch { }
                }

                BeginInvoke(new Action(delegate { ShowSuccess(targetDir, exePath, launched); }));
            }
            catch (Exception ex)
            {
                Log("ERROR: " + ex);
                SetProgress("Error: " + ex.Message, 0);
                BeginInvoke(new Action(delegate { ShowInlineError(ex.Message); }));
            }
            finally
            {
                try { if (isTemp && tempZip != null && File.Exists(tempZip)) File.Delete(tempZip); } catch { }
                try { if (Directory.Exists(extractDir)) Directory.Delete(extractDir, true); } catch { }
            }
        }

        [STAThread]
        public static void Main()
        {
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            Application.Run(new InstallerForm());
        }
    }
}
