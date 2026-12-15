using System;
using System.IO;
using System.Text;
using System.Diagnostics;
using System.Reflection;
using System.Text.RegularExpressions;

class Installer {
    static string Ask(string label, string fallback) {
        Console.Write(label + (fallback == "" ? "" : " [" + fallback + "]") + " > ");
        string value = Console.ReadLine();
        if (value == null) throw new EndOfStreamException();
        return value.Trim() == "" ? fallback : value.Trim();
    }
    static bool Valid(string host, string user, int port) {
        return host.Length <= 253 && Regex.IsMatch(host, @"\A[a-zA-Z0-9][a-zA-Z0-9.-]*\z")
            && (Uri.CheckHostName(host) == UriHostNameType.Dns || Uri.CheckHostName(host) == UriHostNameType.IPv4)
            && Regex.IsMatch(user, @"\A[a-zA-Z_][a-zA-Z0-9_-]{0,63}\z") && port > 0 && port <= 65535;
    }
    static int Run(string[] args) {
        string ssh = Path.Combine(Environment.SystemDirectory, @"OpenSSH\ssh.exe");
        string script;
        using (var reader = new StreamReader(Assembly.GetExecutingAssembly().GetManifestResourceStream("bootstrap")))
            script = reader.ReadToEnd();
        if (!Regex.IsMatch(script, @"(?m)^rev=[a-f0-9]{40}$") || script.Contains("__REPO__")) throw new Exception("Thiếu phiên bản cài đặt.");
        if (!File.Exists(ssh)) throw new Exception("Hãy cài OpenSSH Client trong Windows Optional Features.");
        if (args.Length == 1 && args[0] == "--self-test") {
            if (!Valid("demo.example.org","ubuntu",22) || !Valid("192.0.2.1","root",2222)
                || Valid("-oProxyCommand=x","ubuntu",22) || Valid("a","x y",22) || Valid("a","x",65536))
                return 1;
            Console.WriteLine("OK " + Regex.Match(script, @"rev=[a-f0-9]{40}").Value);
            return 0;
        }
        Console.WriteLine("MartVi Insight  |  Bán hàng  ·  Kho  ·  Phân tích");
        Console.WriteLine("1. Cài đặt hoặc kiểm tra trên VPS Ubuntu riêng (cần quyền quản trị)");
        Console.WriteLine("2. Chỉ kết nối lại");
        string mode = Ask("Chọn", "1");
        if (mode != "1" && mode != "2") throw new Exception("Chọn 1 hoặc 2.");
        string host = Ask("IPv4 hoặc tên miền VPS", "");
        string user = Ask("Tài khoản SSH", "ubuntu");
        int port;
        if (!int.TryParse(Ask("Cổng SSH", "22"), out port) || !Valid(host,user,port))
            throw new Exception("Địa chỉ, tài khoản hoặc cổng không hợp lệ.");
        Console.WriteLine("Đích SSH  " + user + "@" + host + "  |  " + port);
        if (mode == "1") Console.WriteLine("Sẽ cài các gói Ubuntu, Docker và 3 dịch vụ mẫu trong /var/lib/martvi-private-demo.");
        Console.WriteLine("Đối chiếu vân tay SSH với nhà cung cấp VPS. Nhập mật khẩu khi SSH hoặc sudo yêu cầu.");
        if (!Ask("Tiếp tục? (y/N)", "N").Equals("y",StringComparison.OrdinalIgnoreCase)) return 0;
        string command = mode == "1"
            ? "runner=sudo; if [ $(id -u) = 0 ]; then runner=; fi; echo " +
              Convert.ToBase64String(Encoding.UTF8.GetBytes(script)) + " | base64 -d | $runner bash -se"
            : "curl -fsS -o /dev/null http://127.0.0.1:15174/api/health && curl -fsS -o /dev/null http://127.0.0.1:18020/api/health/ && curl -fsS -o /dev/null http://127.0.0.1:15173/api/health/";
        command += " && echo 'Bán hàng  http://127.0.0.1:15174/login' && echo 'Kho       http://127.0.0.1:18020/' && echo 'Phân tích http://127.0.0.1:15173/signin' && echo 'Giữ cửa sổ này khi dùng. Nhấn Enter để ngắt kết nối.' && read -r answer";
        string flags = "-tt -o ExitOnForwardFailure=yes -o ServerAliveInterval=25 -o StrictHostKeyChecking=ask -o ForwardAgent=no";
        foreach (int p in new int[]{15174,18020,15173}) flags += " -L 127.0.0.1:" + p + ":127.0.0.1:" + p;
        var info = new ProcessStartInfo(ssh, flags + " -p " + port + " " + user + "@" + host + " \"" + command + "\"");
        info.UseShellExecute = false;
        using (var child = Process.Start(info)) {
            child.WaitForExit();
            if (child.ExitCode != 0) throw new Exception("SSH hoặc dịch vụ gặp lỗi. Xem thông báo phía trên. Mã " + child.ExitCode);
        }
        return 0;
    }
    static int Main(string[] args) {
        Console.OutputEncoding = new UTF8Encoding(false);
        try { return Run(args); }
        catch (Exception e) {
            Console.Error.WriteLine(e.Message);
            if (args.Length == 0) { Console.WriteLine("Nhấn Enter để đóng."); Console.ReadLine(); }
            return 1;
        }
    }
}
