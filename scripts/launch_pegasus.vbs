' Pegasus - launcher invisivel (zero janela preta)
' Executa: pythonw.exe scripts\launch_pegasus.pyw [argumentos], com janela oculta (estilo 0).
Option Explicit

Dim fso, shell, scriptDir, rootDir, pywScript, pythonCmd, args, i, candidates, c, localAppData

Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")

scriptDir = fso.GetParentFolderName(WScript.ScriptFullName)
rootDir = fso.GetParentFolderName(scriptDir)
pywScript = fso.BuildPath(scriptDir, "launch_pegasus.pyw")

If Not fso.FileExists(pywScript) Then
    MsgBox "Arquivo nao encontrado:" & vbCrLf & pywScript, vbCritical, "Pegasus"
    WScript.Quit 1
End If

pythonCmd = ""
localAppData = shell.ExpandEnvironmentStrings("%LOCALAPPDATA%")

' 1) Variavel de ambiente opcional PEGASUS_PYTHONW
c = shell.ExpandEnvironmentStrings("%PEGASUS_PYTHONW%")
If c <> "%PEGASUS_PYTHONW%" And fso.FileExists(c) Then pythonCmd = """" & c & """"

' 2) Python 3.11 instalado por usuario
If pythonCmd = "" Then
    candidates = Array( _
        localAppData & "\Programs\Python\Python311\pythonw.exe", _
        "C:\Program Files\Python311\pythonw.exe", _
        "C:\Python311\pythonw.exe")
    For Each c In candidates
        If pythonCmd = "" Then
            If fso.FileExists(c) Then pythonCmd = """" & c & """"
        End If
    Next
End If

' 3) Py launcher (pyw.exe -3.11)
If pythonCmd = "" Then
    c = shell.ExpandEnvironmentStrings("%WINDIR%") & "\pyw.exe"
    If fso.FileExists(c) Then pythonCmd = """" & c & """ -3.11"
End If
If pythonCmd = "" Then
    c = localAppData & "\Programs\Python\Launcher\pyw.exe"
    If fso.FileExists(c) Then pythonCmd = """" & c & """ -3.11"
End If

' 4) pythonw.exe no PATH
If pythonCmd = "" Then pythonCmd = "pythonw.exe"

args = ""
For i = 0 To WScript.Arguments.Count - 1
    args = args & " """ & WScript.Arguments(i) & """"
Next

shell.CurrentDirectory = rootDir
On Error Resume Next
shell.Run pythonCmd & " """ & pywScript & """" & args, 0, False
If Err.Number <> 0 Then
    MsgBox "Nao foi possivel iniciar o Pegasus." & vbCrLf & _
           "Instale o Python 3.11 ou defina PEGASUS_PYTHONW com o caminho do pythonw.exe." & vbCrLf & vbCrLf & _
           Err.Description, vbCritical, "Pegasus"
    WScript.Quit 1
End If
On Error GoTo 0
