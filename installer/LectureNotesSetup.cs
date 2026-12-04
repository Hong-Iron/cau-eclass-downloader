// Lecture Notes setup for Windows: a double-click version of the one-line install.
//
// Runs, in its own console window,
//   irm https://raw.githubusercontent.com/Hong-Iron/cau-eclass-downloader/main/install.ps1 | iex
// so it always installs the latest code. Nothing is bundled; the app, Python, the speech model and
// (if you choose) Claude Code are downloaded by the installer. Built by .github/workflows/installers.yml
// with the C# compiler that ships with Windows (.NET Framework 4).
using System;
using System.Diagnostics;
using System.Reflection;
using System.Text;

[assembly: AssemblyTitle("강의 노트 설치")]
[assembly: AssemblyProduct("Lecture Notes")]
[assembly: AssemblyCompany("hong-iron")]
[assembly: AssemblyDescription("Installs Lecture Notes (github.com/Hong-Iron/cau-eclass-downloader)")]

static class Setup
{
    const string Install = "https://raw.githubusercontent.com/Hong-Iron/cau-eclass-downloader/main/install.ps1";

    static int Main()
    {
        try { Console.OutputEncoding = Encoding.UTF8; } catch { }
        Console.Title = "강의 노트 설치";
        Console.WriteLine("강의 노트를 설치합니다. 앱, 파이썬, 음성 인식 모델(약 4.7GB)을 받습니다.");
        Console.WriteLine("관리자 권한은 필요 없습니다. 이 창을 닫으면 설치가 멈춥니다.");
        Console.WriteLine();

        int code;
        try
        {
            ProcessStartInfo info = new ProcessStartInfo("powershell.exe",
                "-NoProfile -ExecutionPolicy Bypass -Command \"irm " + Install + " | iex\"");
            info.UseShellExecute = false;   // same console window, so its questions can be answered here
            // a module path left by PowerShell 7 breaks Windows PowerShell's own modules; it rebuilds the default
            info.EnvironmentVariables.Remove("PSModulePath");
            using (Process p = Process.Start(info))
            {
                p.WaitForExit();
                code = p.ExitCode;
            }
        }
        catch (Exception e)
        {
            Console.WriteLine("PowerShell을 실행하지 못했습니다: " + e.Message);
            code = 1;
        }

        Console.WriteLine();
        Console.WriteLine(code == 0
            ? "설치가 끝났습니다. 바탕 화면이나 시작 메뉴의 '강의 노트'를 여세요."
            : "설치가 끝나지 않았습니다 (코드 " + code + "). 이 파일을 다시 실행하면 이어서 합니다.");
        if (Environment.GetEnvironmentVariable("CI") == null && !Console.IsInputRedirected)
        {
            Console.WriteLine("Enter를 누르면 창이 닫힙니다.");
            Console.ReadLine();
        }
        return code;
    }
}
