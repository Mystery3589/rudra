"""Starter file templates for 'project new --template <language>'."""

from pathlib import Path

# Minimal starter files per language/framework for 'project new --template'.
# Each one writes a real indicator file (pyproject.toml, package.json, ...)
# so the folder is recognized as a project by rudra's own detection too, not
# just via the project.toml marker. Keys are relative paths (may include
# subfolders, e.g. "src/main.rs"); both keys and values are .format()-ed
# with the project name.
_PROJECT_TEMPLATES: dict[str, dict[str, str]] = {
    # ---- languages ----
    "python": {
        "pyproject.toml": '[project]\nname = "{name}"\nversion = "0.1.0"\nrequires-python = ">=3.9"\n',
        "main.py": 'def main():\n    print("Hello from {name}")\n\n\nif __name__ == "__main__":\n    main()\n',
    },
    "node": {
        "package.json": '{{\n  "name": "{name}",\n  "version": "0.1.0",\n  "main": "index.js"\n}}\n',
        "index.js": 'console.log("Hello from {name}");\n',
    },
    "typescript": {
        "package.json": '{{\n  "name": "{name}",\n  "version": "0.1.0",\n  "main": "dist/index.js"\n}}\n',
        "tsconfig.json": '{{\n  "compilerOptions": {{\n    "target": "ES2020",\n    "module": "commonjs",\n    "outDir": "dist",\n    "strict": true\n  }}\n}}\n',
        "src/index.ts": 'console.log("Hello from {name}");\n',
    },
    "rust": {
        "Cargo.toml": '[package]\nname = "{name}"\nversion = "0.1.0"\nedition = "2021"\n',
        "src/main.rs": 'fn main() {{\n    println!("Hello from {name}");\n}}\n',
    },
    "go": {
        "go.mod": "module {name}\n\ngo 1.21\n",
        "main.go": 'package main\n\nimport "fmt"\n\nfunc main() {{\n\tfmt.Println("Hello from {name}")\n}}\n',
    },
    "java": {
        "pom.xml": (
            '<project>\n  <modelVersion>4.0.0</modelVersion>\n'
            "  <groupId>com.example</groupId>\n  <artifactId>{name}</artifactId>\n"
            "  <version>0.1.0</version>\n</project>\n"
        ),
        "src/main/java/Main.java": (
            'public class Main {{\n    public static void main(String[] args) {{\n'
            '        System.out.println("Hello from {name}");\n    }}\n}}\n'
        ),
    },
    "kotlin": {
        "build.gradle.kts": (
            'plugins {{\n    kotlin("jvm") version "1.9.0"\n    application\n}}\n\n'
            'application {{\n    mainClass.set("MainKt")\n}}\n'
        ),
        "src/main/kotlin/Main.kt": 'fun main() {{\n    println("Hello from {name}")\n}}\n',
    },
    "scala": {
        "build.sbt": 'name := "{name}"\nversion := "0.1.0"\nscalaVersion := "3.3.1"\n',
        "src/main/scala/Main.scala": 'object Main extends App {{\n  println("Hello from {name}")\n}}\n',
    },
    "swift": {
        "Package.swift": (
            '// swift-tools-version:5.9\nimport PackageDescription\n\n'
            'let package = Package(\n    name: "{name}",\n    targets: [\n'
            '        .executableTarget(name: "{name}")\n    ]\n)\n'
        ),
        "Sources/{name}/main.swift": 'print("Hello from {name}")\n',
    },
    "elixir": {
        "mix.exs": (
            'defmodule App.MixProject do\n  use Mix.Project\n\n  def project do\n'
            '    [\n      app: :{name},\n      version: "0.1.0",\n      elixir: "~> 1.15"\n    ]\n  end\nend\n'
        ),
        "lib/main.ex": 'defmodule App do\n  def main do\n    IO.puts("Hello from {name}")\n  end\nend\n',
    },
    "haskell": {
        "{name}.cabal": (
            "cabal-version: 2.4\nname: {name}\nversion: 0.1.0.0\n\n"
            "executable {name}\n    main-is: Main.hs\n    hs-source-dirs: app\n    build-depends: base\n"
        ),
        "app/Main.hs": 'main :: IO ()\nmain = putStrLn "Hello from {name}"\n',
    },
    "ruby": {
        "Gemfile": 'source "https://rubygems.org"\n',
        "main.rb": 'puts "Hello from {name}"\n',
    },
    "php": {
        "composer.json": '{{\n  "name": "{name}",\n  "require": {{}}\n}}\n',
        "index.php": '<?php\necho "Hello from {name}";\n',
    },
    "dotnet": {
        "{name}.csproj": (
            '<Project Sdk="Microsoft.NET.Sdk">\n  <PropertyGroup>\n'
            "    <OutputType>Exe</OutputType>\n    <TargetFramework>net8.0</TargetFramework>\n"
            "  </PropertyGroup>\n</Project>\n"
        ),
        "Program.cs": 'Console.WriteLine("Hello from {name}");\n',
    },
    "c": {
        "Makefile": (
            "CC = gcc\nCFLAGS = -Wall\n\n{name}: main.c\n\t$(CC) $(CFLAGS) -o {name} main.c\n\n"
            "clean:\n\trm -f {name}\n"
        ),
        "main.c": '#include <stdio.h>\n\nint main(void) {{\n    printf("Hello from {name}\\n");\n    return 0;\n}}\n',
    },
    "cpp": {
        "CMakeLists.txt": "cmake_minimum_required(VERSION 3.10)\nproject({name})\nadd_executable({name} main.cpp)\n",
        "main.cpp": (
            '#include <iostream>\n\nint main() {{\n'
            '    std::cout << "Hello from {name}" << std::endl;\n    return 0;\n}}\n'
        ),
    },
    "flutter": {
        "pubspec.yaml": "name: {name}\ndescription: A new Flutter project.\nversion: 0.1.0\n",
        "lib/main.dart": 'void main() {{\n  print("Hello from {name}");\n}}\n',
    },
    "dart": {
        "pubspec.yaml": 'name: {name}\ndescription: A new Dart project.\nversion: 0.1.0\nenvironment:\n  sdk: ">=3.0.0 <4.0.0"\n',
        "bin/main.dart": 'void main() {{\n  print("Hello from {name}");\n}}\n',
    },
    "perl": {
        "cpanfile": "# Dependencies for {name}\n",
        "main.pl": 'use strict;\nuse warnings;\n\nprint "Hello from {name}\\n";\n',
    },
    "lua": {
        "{name}.rockspec": 'package = "{name}"\nversion = "0.1.0-1"\nsource = {{\n   url = ""\n}}\n',
        "main.lua": 'print("Hello from {name}")\n',
    },
    # ---- frameworks ----
    "react": {
        "package.json": (
            '{{\n  "name": "{name}",\n  "version": "0.1.0",\n  "type": "module",\n'
            '  "scripts": {{\n    "dev": "vite",\n    "build": "vite build"\n  }},\n'
            '  "dependencies": {{\n    "react": "^18.2.0",\n    "react-dom": "^18.2.0"\n  }},\n'
            '  "devDependencies": {{\n    "vite": "^5.0.0",\n    "@vitejs/plugin-react": "^4.0.0"\n  }}\n}}\n'
        ),
        "index.html": (
            '<!doctype html>\n<html>\n  <head>\n    <meta charset="UTF-8" />\n    <title>{name}</title>\n  </head>\n'
            '  <body>\n    <div id="root"></div>\n    <script type="module" src="/src/main.jsx"></script>\n  </body>\n</html>\n'
        ),
        "src/main.jsx": (
            'import React from "react";\nimport ReactDOM from "react-dom/client";\nimport App from "./App.jsx";\n\n'
            'ReactDOM.createRoot(document.getElementById("root")).render(<App />);\n'
        ),
        "src/App.jsx": 'export default function App() {{\n  return <h1>Hello from {name}</h1>;\n}}\n',
    },
    "vue": {
        "package.json": (
            '{{\n  "name": "{name}",\n  "version": "0.1.0",\n  "type": "module",\n'
            '  "scripts": {{\n    "dev": "vite",\n    "build": "vite build"\n  }},\n'
            '  "dependencies": {{\n    "vue": "^3.4.0"\n  }},\n'
            '  "devDependencies": {{\n    "vite": "^5.0.0",\n    "@vitejs/plugin-vue": "^5.0.0"\n  }}\n}}\n'
        ),
        "index.html": (
            '<!doctype html>\n<html>\n  <head>\n    <meta charset="UTF-8" />\n    <title>{name}</title>\n  </head>\n'
            '  <body>\n    <div id="app"></div>\n    <script type="module" src="/src/main.js"></script>\n  </body>\n</html>\n'
        ),
        "src/main.js": 'import {{ createApp }} from "vue";\nimport App from "./App.vue";\n\ncreateApp(App).mount("#app");\n',
        "src/App.vue": '<template>\n  <h1>Hello from {name}</h1>\n</template>\n',
    },
    "express": {
        "package.json": (
            '{{\n  "name": "{name}",\n  "version": "0.1.0",\n  "main": "index.js",\n'
            '  "scripts": {{\n    "start": "node index.js"\n  }},\n'
            '  "dependencies": {{\n    "express": "^4.19.0"\n  }}\n}}\n'
        ),
        "index.js": (
            'const express = require("express");\nconst app = express();\n\n'
            'app.get("/", (req, res) => res.send("Hello from {name}"));\n\n'
            'app.listen(3000, () => console.log("{name} listening on port 3000"));\n'
        ),
    },
    "django": {
        "requirements.txt": "Django>=5.0\n",
        "manage.py": (
            '#!/usr/bin/env python\nimport os\nimport sys\n\n'
            'if __name__ == "__main__":\n    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "{name}.settings")\n'
            "    from django.core.management import execute_from_command_line\n    execute_from_command_line(sys.argv)\n"
        ),
        "{name}/__init__.py": "",
        "{name}/settings.py": '# Minimal Django settings for {name}\nSECRET_KEY = "change-me"\nDEBUG = True\nINSTALLED_APPS = []\n',
    },
    "flask": {
        "requirements.txt": "Flask>=3.0\n",
        "app.py": (
            'from flask import Flask\n\napp = Flask(__name__)\n\n\n'
            '@app.route("/")\ndef home():\n    return "Hello from {name}"\n\n\n'
            'if __name__ == "__main__":\n    app.run(debug=True)\n'
        ),
    },
}


def _scaffold_template(folder: Path, name: str, language: str) -> list[str]:
    """Write the starter files for `language` into `folder` (skipping any that
    already exist). Returns the relative paths actually written."""
    template = _PROJECT_TEMPLATES.get(language)
    if not template:
        return []
    written: list[str] = []
    for rel_path_tpl, content_tpl in template.items():
        rel_path = rel_path_tpl.format(name=name)
        file_path = folder / rel_path
        if file_path.exists():
            continue
        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_text(content_tpl.format(name=name))
        written.append(rel_path)
    return written

