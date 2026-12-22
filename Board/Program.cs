using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.Json.Nodes;
using Microsoft.Win32;
using Microsoft.Web.WebView2.WinForms;
using Microsoft.Web.WebView2.Core;

namespace Board;
static class Program {
 [STAThread] static void Main(string[] args){
  ApplicationConfiguration.Initialize();
  // Keep the original launch path even if a newer build replaces the EXE on disk.
  var executable=Application.ExecutablePath;
  var test=args.Contains("--test");
  try{
   using(var mutex=new Mutex(true,"Local\\WorkBoardCommunity_v1"+(test?"Test":""),out var first)){
    if(!first){if(!args.Contains("--startup"))Native.PostMessage((IntPtr)65535,Native.Wake,0,0);return;}
    using var window=new Window(args);
    Application.Run(window);
    if(!window.RestartRequested)return;
   }
   // The old tray icon and single-instance mutex are gone before relaunch.
   var start=new ProcessStartInfo(executable){UseShellExecute=false,WorkingDirectory=AppContext.BaseDirectory};
   start.ArgumentList.Add("--startup");
   if(test)start.ArgumentList.Add("--test");
   Process.Start(start)?.Dispose();
  }catch(Exception e){MessageBox.Show(e.Message,"工作板");}
 }
}
static class Native {
 [DllImport("user32.dll")] public static extern int RegisterWindowMessage(string name);
 public static int Wake=RegisterWindowMessage("WorkBoardCommunity_Show_v1");
 [DllImport("user32.dll")] public static extern bool PostMessage(IntPtr handle,int msg,int w,int l);
 [DllImport("user32.dll")] public static extern bool ReleaseCapture();
}
class Window:Form {
 readonly WebView2 web=new(){Dock=DockStyle.Fill};
 readonly NotifyIcon tray=new();
 readonly string root;
 string FileAt(string name)=>Path.Combine(root,name);
 const string RunKey=@"Software\Microsoft\Windows\CurrentVersion\Run";
 const string AppKey="WorkBoardCommunity";
 bool Auto=>Registry.CurrentUser.OpenSubKey(RunKey)?.GetValue(AppKey)!=null;
 JsonObject data=new();
 bool quitting,ready,testing,expanded;
 public bool RestartRequested{get;private set;}
 Rectangle beforeExpand,afterExpand;
 int panelMin;
 void TogglePanel(bool show){
  if(show==expanded)return;
  var area=Screen.FromRectangle(Bounds).WorkingArea;
  if(show){
   expanded=true;
   beforeExpand=Bounds;
   int width=Math.Min(Width*2-Padding.Horizontal,area.Width);
   int x=Math.Clamp(Right-width,area.Left,area.Right-width);
   MinimumSize=new Size(Math.Min(area.Width,2*panelMin-Padding.Horizontal),MinimumSize.Height);
   Bounds=new Rectangle(x,Top,width,Height);
   afterExpand=Bounds;
  }else{
   var target=CompactBounds();expanded=false;
   MinimumSize=new Size(panelMin,MinimumSize.Height);
   Bounds=target;
  }
 }
 Rectangle CompactBounds(){
  if(!expanded)return Bounds;
  if(Bounds==afterExpand)return beforeExpand;
  int width=(Width+Padding.Horizontal)/2;
  return new Rectangle(Right-width,Top,width,Height);
 }
 public Window(string[] args){
  testing=args.Contains("--test");
  root=testing?Path.Combine(Path.GetTempPath(),"WorkBoardCommunitySmoke"):Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"WorkBoardCommunity");
  Directory.CreateDirectory(root);
  if(File.Exists(FileAt("工作板.json")))data=JsonNode.Parse(File.ReadAllText(FileAt("工作板.json")))!.AsObject();
  if(testing)Export();
  else{
   var dir=AppContext.BaseDirectory;
   var start=new ProcessStartInfo(Environment.GetEnvironmentVariable("WORKBOARD_PYTHON") ?? "python.exe"){
    UseShellExecute=false,CreateNoWindow=true,RedirectStandardInput=true,RedirectStandardOutput=true,
    StandardInputEncoding=new UTF8Encoding(false),StandardOutputEncoding=Encoding.UTF8,WorkingDirectory=dir
   };
   start.ArgumentList.Add("-X");start.ArgumentList.Add("utf8");
   start.ArgumentList.Add(Path.Combine(dir,"desktop.py"));start.ArgumentList.Add(root);
   service=Process.Start(start)!;
   snapshot=Call(new JsonObject{["cmd"]="view"});
   if(snapshot["failed"]!=null)throw new Exception(snapshot["failed"]!.ToString());
   data["state"]??=new JsonObject();
   data["state"]!.AsObject().Remove("tasks");data.Remove("history");
   Export();
  }
  if(Directory.Exists(FileAt("ClipImages"))){
   var used=new HashSet<string>();
   if(data["state"]?["clips"] is JsonArray clips)
    foreach(var clip in clips)if(clip is JsonObject obj)used.Add(obj["image"]?.ToString()??"");
   foreach(var file in Directory.EnumerateFiles(FileAt("ClipImages"),"*.png")){
    var id=Path.GetFileNameWithoutExtension(file);
    if(Guid.TryParseExact(id,"N",out _)&&!used.Contains(id))try{File.Delete(file);}catch(IOException){}
   }
  }
  Text="工作板";Icon=Icon.ExtractAssociatedIcon(Application.ExecutablePath);
  FormBorderStyle=FormBorderStyle.None;ShowInTaskbar=false;StartPosition=FormStartPosition.Manual;
  BackColor=Color.FromArgb(245,222,151);
  int px(int n)=>(int)Math.Ceiling(n*DeviceDpi/96d);
  Padding=new Padding(px(4));MinimumSize=new Size(px(356),px(310));
  panelMin=MinimumSize.Width;var area=Screen.PrimaryScreen!.WorkingArea;
  Size=new Size(data["w"]?.GetValue<int>()??px(420),data["h"]?.GetValue<int>()??Math.Min(area.Height,px(610)));
  Location=new Point(data["x"]?.GetValue<int>()??area.Right-Width-25,data["y"]?.GetValue<int>()??area.Top+24);
  area=Screen.FromRectangle(Bounds).WorkingArea;
  Size=new Size(Math.Min(Width,area.Width),Math.Min(Height,area.Height));
  Location=new Point(Math.Clamp(Left,area.Left,area.Right-Width),Math.Clamp(Top,area.Top,area.Bottom-Height));
  TopMost=data["pin"]?.GetValue<bool>()??false;
  Controls.Add(web);
  tray.Icon=Icon;tray.Text="工作板";tray.Visible=true;
  tray.MouseClick+=(_,e)=>{if(e.Button==MouseButtons.Left){Reveal();}};
  var menu=new ContextMenuStrip();
  menu.Items.Add("显示工作板",null,(_,_)=>Reveal());
  menu.Items.Add("设置",null,(_,_)=>{Reveal();if(ready)Send("settings");});
  menu.Items.Add("打开归档",null,(_,_)=>OpenArchive());
  menu.Items.Add(new ToolStripSeparator());
  var restart=menu.Items.Add("重启",null,(_,_)=>{
   if(quitting)return;
   if(!File.Exists(Application.ExecutablePath)){
    MessageBox.Show("未找到工作板程序，请等更新完成后再重启。","工作板");
    return;
   }
   RestartRequested=true;
   quitting=true;
   Close();
  });
  menu.Items.Add("退出",null,(_,_)=>{quitting=true;Close();});
  tray.ContextMenuStrip=menu;
  if(testing&&args.Contains("--test-restart"))restartAfterTest=restart;
  ResizeEnd+=(_,_)=>Save();
  Shown+=async (_,_)=>{
   try{
    if(args.Contains("--startup") && data["windowVisible"]?.GetValue<bool>()==false)Hide();
    RememberVisibility();
    var env=await CoreWebView2Environment.CreateAsync(null,FileAt("WebView"));
    await web.EnsureCoreWebView2Async(env);
    var core=web.CoreWebView2;
    Directory.CreateDirectory(FileAt("ClipImages"));
    core.SetVirtualHostNameToFolderMapping("clips.local.invalid",FileAt("ClipImages"),CoreWebView2HostResourceAccessKind.Allow);
    web.AllowExternalDrop=false;
    core.Settings.AreDefaultContextMenusEnabled=false;core.Settings.AreDevToolsEnabled=false;
    core.Settings.IsZoomControlEnabled=false;core.Settings.AreBrowserAcceleratorKeysEnabled=false;
    core.NewWindowRequested+=(_,e)=>e.Handled=true;
    bool first=true;core.NavigationStarting+=(_,e)=>{if(!first||!e.Uri.StartsWith("data:text/html"))e.Cancel=true;first=false;};
    core.WebMessageReceived+=(_,e)=>Receive(JsonNode.Parse(e.WebMessageAsJson)!.AsObject());
    using var sr=new StreamReader(typeof(Window).Assembly.GetManifestResourceStream("board.html")!);
    web.NavigateToString(sr.ReadToEnd());
   }catch(Exception e){if(testing)File.WriteAllText(FileAt("log"),e.ToString());else MessageBox.Show(e.Message,"工作板启动失败");quitting=true;Close();}
  };
 }
 ToolStripItem? restartAfterTest;
 Process? service;
 JsonObject? snapshot;
 JsonObject Call(JsonObject body){
  service!.StandardInput.WriteLine(body.ToJsonString());service.StandardInput.Flush();
  var result=JsonNode.Parse(service.StandardOutput.ReadLine()??throw new Exception("本地数据服务已退出，请检查数据库或迁移格式"))!.AsObject();
  if(result["failed"]==null)snapshot=result;
  return result;
 }
 // Record explicit visibility changes only. Shutdown can hide the form automatically.
 void RememberVisibility(){
  if(data["windowVisible"]?.GetValue<bool>()==Visible)return;
  data["windowVisible"]=Visible;
  Save();
 }
 void HideToTray(){Hide();RememberVisibility();}
 void Reveal(){Show();Activate();BringToFront();web.Focus();RememberVisibility();}
 void Send(string cmd)=>web.CoreWebView2.PostWebMessageAsJson(new JsonObject{["cmd"]=cmd,["snapshot"]=snapshot?.DeepClone(),["state"]=data["state"]?.DeepClone(),["pin"]=TopMost,["auto"]=Auto,["test"]=testing}.ToJsonString());
 void Receive(JsonObject m){
  try{
   switch(m["cmd"]!.ToString()){
    case "rpc":
     var result=Call(m["body"]!.AsObject());
     web.CoreWebView2.PostWebMessageAsJson(new JsonObject{["cmd"]="reply",["seq"]=m["seq"]!.DeepClone(),["result"]=result}.ToJsonString());
     break;
    case "theme":BackColor=ColorTranslator.FromHtml(m["color"]!.ToString());break;
    case "ready":ready=true;Send("init");break;
    case "save":data["state"]=m["state"]!.DeepClone();Save();break;
    case "pin":TopMost=m["value"]!.GetValue<bool>();Save();break;
    case "panel":TogglePanel(m["value"]!.GetValue<bool>());break;
    case "pasteImage":PasteImage(m);break;
    case "copyImage":
     var imagePath=ImagePath(m["image"]!.ToString());
     using(var bitmap=new Bitmap(imagePath))Clipboard.SetImage(bitmap);
     SendClip("copied",m["id"]!.GetValue<int>());
     break;
    case "copyText":
     var text=m["text"]!.ToString();
     if(text.Length>0){
      Clipboard.SetText(text);
      web.CoreWebView2.PostWebMessageAsJson(new JsonObject{["cmd"]="copied",["id"]=m["id"]!.GetValue<int>()}.ToJsonString());
     }
     break;
    case "hide":HideToTray();break;
    case "drag":Native.ReleaseCapture();Native.PostMessage(Handle,161,2,0);break;
    case "pickFolder":BeginInvoke(()=>PickFolder(m));break;
    case "openFolder":BeginInvoke(()=>OpenFolder(m["index"]!.GetValue<int>()));break;
    case "archive":OpenArchive();break;
    case "auto":
     if(!testing){using var key=Registry.CurrentUser.CreateSubKey(RunKey);
     if(m["value"]!.GetValue<bool>())key.SetValue(AppKey,"\""+Application.ExecutablePath+"\" --startup");
     else key.DeleteValue(AppKey,false);}Send("sync");break;
    case "test":if(testing){
     if(restartAfterTest!=null){
      File.WriteAllText(FileAt("restart.txt"),Environment.ProcessId.ToString());
      BeginInvoke(restartAfterTest.PerformClick);
      break;
     }
     File.WriteAllText(FileAt("pid.txt"),Environment.ProcessId.ToString());
     File.WriteAllText(FileAt("visible.txt"),Visible.ToString());File.WriteAllText(FileAt("result.txt"),m["result"]!.ToString());quitting=true;BeginInvoke(Close);}break;
   }
  }catch(Exception e){MessageBox.Show(e.Message,"工作板操作失败");}
 }
 void Write(string name,string text){
  var path=FileAt(name);File.WriteAllText(path+".tmp",text,new UTF8Encoding(true));File.Move(path+".tmp",path,true);
 }
 void Save(){
  var compact=CompactBounds();data["x"]=compact.Left;data["y"]=compact.Top;data["w"]=compact.Width;data["h"]=compact.Height;data["pin"]=TopMost;
  Write("工作板.json",data.ToJsonString());
 }
 void Export(){
  var sb=new StringBuilder("工作板 · 已完成与已取消（自动生成）\r\n");
  if((snapshot??data)["history"] is JsonArray history)foreach(var t in history.OrderByDescending(t=>t![5]!.ToString())){
   string date=t![3]!.ToString();
   sb.AppendLine($"\r\n{t[5]}  {(t[1]!.ToString()=="4"?"已完成":"已取消")}  {t[0]}");
   sb.AppendLine($"任务日期  {(date==""?"未指定（跟随今天）":date)}    重要性  {t[2]!.GetValue<int>()/2.0} 星");
   if(t.AsArray().Count>6&&!string.IsNullOrEmpty(t[6]?.ToString()))sb.AppendLine($"文件夹  {t[6]}");
   if(t[4]!.ToString()!="")sb.AppendLine(t[4]!.ToString());
   if(t.AsArray().Count>7&&t[7] is JsonArray subs)
    foreach(var sub in subs)sb.AppendLine($"  [{(sub!["done"]!.GetValue<bool>()?"√":" ")}] {sub["name"]}");
  }
  Write("已完成列表.txt",sb.ToString());
 }
 string ImagePath(string id)=>FileAt(Path.Combine("ClipImages",Guid.ParseExact(id,"N").ToString("N")+".png"));
 void SendClip(string cmd,int id=0,string image=""){
  web.CoreWebView2.PostWebMessageAsJson(new JsonObject{["cmd"]=cmd,["id"]=id,["image"]=image}.ToJsonString());
 }
 void PasteImage(JsonObject m){
  if(Clipboard.ContainsFileDropList()){SendClip("fileRejected");return;}
  string id=Guid.NewGuid().ToString("N");
  var bytes=Convert.FromBase64String(m["png"]!.ToString());
  using var stream=new MemoryStream(bytes);
  using var bitmap=new Bitmap(stream);
  bitmap.Save(ImagePath(id),System.Drawing.Imaging.ImageFormat.Png);
  SendClip("imageAdded",0,id);
 }
 void PickFolder(JsonObject message){
  try{
   using var dialog=new FolderBrowserDialog{Description="选择任务关联的文件夹",UseDescriptionForTitle=true,ShowNewFolderButton=true};
   string path=message["path"]?.ToString()??"";
   if(Directory.Exists(path))dialog.InitialDirectory=path;
   if(dialog.ShowDialog(this)!=DialogResult.OK)return;
   web.CoreWebView2.PostWebMessageAsJson(new JsonObject{
    ["cmd"]="picked",["path"]=dialog.SelectedPath,["request"]=message["request"]!.DeepClone()
   }.ToJsonString());
  }catch(Exception e){MessageBox.Show(this,e.Message,"无法选择文件夹");}
 }
 void OpenFolder(int index){
  try{
   var row=(snapshot??data["state"]!)["tasks"]![index]!.AsArray();
   string path=row.Count>6?row[6]?.ToString()??"":"";
   if(!Path.IsPathFullyQualified(path)||!Directory.Exists(path)){
    MessageBox.Show(this,"文件夹不存在或暂时无法访问。请展开任务状态重新关联。\n"+path,"工作板");return;
   }
   var info=new ProcessStartInfo(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Windows),"explorer.exe")){UseShellExecute=false};
   info.ArgumentList.Add(path);
   Process.Start(info);
  }catch(Exception e){MessageBox.Show(this,e.Message,"无法打开文件夹");}
 }
 void OpenArchive(){try{Export();Process.Start(new ProcessStartInfo(FileAt("已完成列表.txt")){UseShellExecute=true});}catch(Exception e){MessageBox.Show(e.Message);}}
 protected override void OnFormClosing(FormClosingEventArgs e){
  if(!quitting&&e.CloseReason==CloseReason.UserClosing){e.Cancel=true;HideToTray();return;}
  Save();
  if(service!=null){
   service.StandardInput.Close();
   if(RestartRequested)service.WaitForExit(3000);
   service.Dispose();
  }
  tray.Dispose();
  base.OnFormClosing(e);
 }
 protected override void WndProc(ref Message m){
  if(m.Msg==Native.Wake&&IsHandleCreated){Reveal();return;}
  if(m.Msg==132){
   var p=PointToClient(Cursor.Position);
   int x=p.X<14?-1:p.X>=Width-14?1:0,y=p.Y<14?-1:p.Y>=Height-14?1:0;
   if(x!=0||y!=0){m.Result=(IntPtr)(y<0?13+x:y>0?16+x:x<0?10:11);return;}
  }
  base.WndProc(ref m);
 }
}
