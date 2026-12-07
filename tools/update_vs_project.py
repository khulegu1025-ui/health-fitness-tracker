"""Regenerate the Visual Studio project file (HealthFitnessTracker.pyproj).

Visual Studio's Python project lists every file explicitly. Run this script
after adding or removing files so the Solution Explorer stays in sync:

    python tools/update_vs_project.py
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROJECT_FILE = ROOT / "HealthFitnessTracker.pyproj"
PROJECT_GUID = "{6D1E3C7A-4B52-4F0E-9A31-2C8B5E7F9D10}"
SKIP_DIRS = {".git", ".github", ".vs", ".venv", "venv", "env", "__pycache__", "data", "exports", "logs", "database"}
CONTENT_SUFFIXES = {".sql", ".ini", ".md", ".txt", ".cfg", ".png", ".bat", ".sh", ".yml"}
SKIP_FILES = {"docs/REPORT.md", "docs/PRESENTATION.md", "docs/UI_UX_UPDATE.md", "UpgradeLog.htm"}

TEMPLATE = """<Project DefaultTargets="Build" xmlns="http://schemas.microsoft.com/developer/msbuild/2003" ToolsVersion="4.0">
  <PropertyGroup>
    <Configuration Condition=" '$(Configuration)' == '' ">Debug</Configuration>
    <SchemaVersion>2.0</SchemaVersion>
    <ProjectGuid>{guid}</ProjectGuid>
    <ProjectHome>.</ProjectHome>
    <StartupFile>main.py</StartupFile>
    <SearchPath>.</SearchPath>
    <WorkingDirectory>.</WorkingDirectory>
    <OutputPath>.</OutputPath>
    <Name>HealthFitnessTracker</Name>
    <RootNamespace>HealthFitnessTracker</RootNamespace>
    <LaunchProvider>Standard Python launcher</LaunchProvider>
    <EnableNativeCodeDebugging>False</EnableNativeCodeDebugging>
    <TestFramework>unittest</TestFramework>
    <UnitTestPattern>test_*.py</UnitTestPattern>
    <UnitTestRootDirectory>.</UnitTestRootDirectory>
    <InterpreterId>MSBuild|.venv|$(MSBuildProjectFullPath)</InterpreterId>
  </PropertyGroup>
  <PropertyGroup Condition=" '$(Configuration)' == 'Debug' ">
    <DebugSymbols>true</DebugSymbols>
    <EnableUnmanagedDebugging>false</EnableUnmanagedDebugging>
  </PropertyGroup>
  <PropertyGroup Condition=" '$(Configuration)' == 'Release' ">
    <DebugSymbols>true</DebugSymbols>
    <EnableUnmanagedDebugging>false</EnableUnmanagedDebugging>
  </PropertyGroup>
  <ItemGroup>
{compile}
  </ItemGroup>
  <ItemGroup>
{content}
  </ItemGroup>
  <ItemGroup>
{folders}
  </ItemGroup>
  <ItemGroup>
    <Interpreter Include=".venv\\">
      <Id>.venv</Id>
      <Version>3.13</Version>
      <Description>.venv (Python 3.13 (64-bit))</Description>
      <InterpreterPath>Scripts\\python.exe</InterpreterPath>
      <WindowsInterpreterPath>Scripts\\pythonw.exe</WindowsInterpreterPath>
      <PathEnvironmentVariable>PYTHONPATH</PathEnvironmentVariable>
      <Architecture>X64</Architecture>
    </Interpreter>
  </ItemGroup>
  <Import Project="$(MSBuildExtensionsPath32)\\Microsoft\\VisualStudio\\v$(VisualStudioVersion)\\Python Tools\\Microsoft.PythonTools.targets" />
</Project>
"""


def project_files() -> tuple[list[str], list[str], list[str]]:
    compile_items: list[str] = []
    content_items: list[str] = []
    folders: set[str] = set()
    for path in sorted(ROOT.rglob("*")):
        relative = path.relative_to(ROOT)
        if (any(part in SKIP_DIRS for part in relative.parts) or not path.is_file()
                or relative.as_posix() in SKIP_FILES):
            continue
        windows_path = str(relative).replace("/", "\\")
        if path.suffix == ".py":
            compile_items.append(windows_path)
        elif path.suffix in CONTENT_SUFFIXES or path.name in ("LICENSE", ".gitignore", ".gitattributes"):
            content_items.append(windows_path)
        else:
            continue
        for parent in relative.parents:
            if str(parent) != ".":
                folders.add(str(parent).replace("/", "\\") + "\\")
    return compile_items, content_items, sorted(folders)


def main() -> None:
    compile_items, content_items, folders = project_files()
    text = TEMPLATE.format(
        guid=PROJECT_GUID,
        compile="\n".join(f'    <Compile Include="{item}" />' for item in compile_items),
        content="\n".join(f'    <Content Include="{item}" />' for item in content_items),
        folders="\n".join(f'    <Folder Include="{item}" />' for item in folders),
    )
    PROJECT_FILE.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))
    print(f"Wrote {PROJECT_FILE.name}: {len(compile_items)} Python files, {len(content_items)} other files")


if __name__ == "__main__":
    main()
