package study.solvealoud.quest;

import android.app.Activity;
import android.content.*;
import android.content.pm.PackageManager;
import android.os.*;
import android.webkit.*;
import android.net.Uri;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.*;
import org.json.*;

public final class MainActivity extends Activity {
    static final String HOST="appassets.androidplatform.net", HOME="https://"+HOST+"/index.html";
    static final String HEAD="horizonos.permission.HEADSET_CAMERA",CAM="android.permission.CAMERA",MIC="android.permission.RECORD_AUDIO";
    private WebView web;
    private Voice voice;
    private PageCamera camera;
    private Notebook notebook;
    private Computer computer;
    private volatile boolean dead;
    private volatile byte[] photo;
    private String export;
    private ValueCallback<Uri[]> pending;
    private final ExecutorService io=Executors.newSingleThreadExecutor();

    @Override public void onCreate(Bundle state){
        super.onCreate(state);
        getWindow().setStatusBarColor(0xff102630);
        getWindow().setNavigationBarColor(0xff102630);
        voice=new Voice(this,this::event);
        notebook=new Notebook(this,this::event);
        computer=new Computer(this,this::event);
        web=new WebView(this);
        web.setBackgroundColor(0xff102630);
        WebSettings settings=web.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setMediaPlaybackRequiresUserGesture(false);
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(true); // Only URIs explicitly selected by the system picker.
        settings.setTextZoom(100);
        settings.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        settings.setJavaScriptCanOpenWindowsAutomatically(false);
        settings.setCacheMode(WebSettings.LOAD_NO_CACHE);
        web.setWebViewClient(new WebViewClient(){
            @Override public boolean shouldOverrideUrlLoading(WebView w,WebResourceRequest request){return true;}
            @Override public WebResourceResponse shouldInterceptRequest(WebView w, WebResourceRequest r){
                Uri u=r.getUrl();
                if("https".equals(u.getScheme())&&HOST.equals(u.getAuthority())&&"GET".equals(r.getMethod())){
                    String p=u.getPath();
                    if(p!=null && p.matches("/[A-Za-z0-9_.\\-/]+") && !p.contains("..")){
                        if(p.equals("/snapshot.jpg")){
                            byte[] data=photo;
                            if(data!=null){photo=null;return response("image/jpeg",new ByteArrayInputStream(data));}
                        }else try{
                            String type=p.endsWith(".html")?"text/html":p.endsWith(".css")?"text/css":
                                p.endsWith(".js")||p.endsWith(".mjs")?"application/javascript":
                                p.endsWith(".woff2")?"font/woff2":p.endsWith(".svg")?"image/svg+xml":
                                p.endsWith(".wasm")?"application/wasm":"application/octet-stream";
                            return response(type,getAssets().open(p.substring(1)));
                        }catch(IOException ignored){}
                    }
                }
                return new WebResourceResponse("text/plain","utf-8",404,"Missing",null,new ByteArrayInputStream(new byte[0]));
            }
            private WebResourceResponse response(String type,InputStream in){
                WebResourceResponse result=new WebResourceResponse(type,type.startsWith("text/")||type.contains("javascript")?"utf-8":null,in);
                java.util.Map<String,String> headers=new java.util.HashMap<>();
                headers.put("Cache-Control","no-store");headers.put("X-Content-Type-Options","nosniff");
                result.setResponseHeaders(headers);return result;
            }
        });
        web.setWebChromeClient(new WebChromeClient(){
            @Override public boolean onShowFileChooser(WebView view,ValueCallback<Uri[]> result,FileChooserParams params){
                if(pending!=null)pending.onReceiveValue(null);
                pending=result;
                Intent i=new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*");
                try{startActivityForResult(i,10);}
                catch(ActivityNotFoundException e){
                    try{startActivityForResult(new Intent(Intent.ACTION_GET_CONTENT).setType("*/*"),10);}
                    catch(ActivityNotFoundException missing){
                        pending.onReceiveValue(null);pending=null;
                        event("error","The headset has no file picker. Use paste or the camera.");
                    }
                }
                return true;
            }
        });
        web.addJavascriptInterface(new Bridge(),"Quest");
        setContentView(web);
        web.loadUrl(HOME);
    }
    private void event(String type,String detail){
        if(dead)return;
        runOnUiThread(()->{
            if(!dead)web.evaluateJavascript("window.onQuest && onQuest("+JSONObject.quote(type)+","+JSONObject.quote(detail==null?"":detail)+")",null);
        });
    }
    private boolean granted(String permission){return checkSelfPermission(permission)==PackageManager.PERMISSION_GRANTED;}
    private void capture(){
        if(camera!=null)return;
        voice.stop();
        if(!granted(HEAD)&&!granted(CAM)){requestPermissions(new String[]{HEAD,CAM},11);return;}
        camera=new PageCamera(this,(jpeg,err)->{
            camera=null;
            if(err!=null)event("error",err);
            if(jpeg!=null){photo=jpeg;event("photo","/snapshot.jpg?"+System.nanoTime());}
        });
        camera.open();
    }
    @Override public void onRequestPermissionsResult(int req,String[] names,int[] results){
        super.onRequestPermissionsResult(req,names,results);
        if(req==11){
            if(granted(HEAD)||granted(CAM))capture();else event("error","Enable headset camera access to scan a page.");
        }else if(req==12){
            if(granted(MIC))voice.listen();else event("voiceError","Allow microphone access or type a question.");
        }
    }
    @Override protected void onActivityResult(int request,int result,Intent data){
        super.onActivityResult(request,result,data);
        Uri uri=result==RESULT_OK && data!=null ? data.getData() : null;
        if(uri!=null && !"content".equals(uri.getScheme()))uri=null;
        if(request==10 && pending!=null){
            pending.onReceiveValue(uri==null?null:new Uri[]{uri});pending=null;
        }
        if(request==13){
            String text=export;export=null;
            final Uri dest=uri;
            if(dest!=null && text!=null)io.execute(()->{
                try(OutputStream stream=getContentResolver().openOutputStream(dest,"wt")){
                    if(stream==null)throw new IOException();
                    stream.write(text.getBytes(StandardCharsets.UTF_8));
                    stream.flush();event("notice","Reading exported.");
                }catch(Exception ignored){event("error","Could not export. Try another location.");}
            });
        }
    }
    private final class Bridge {
        @JavascriptInterface public void command(String request){
            if(dead||request==null||request.length()>24000000)return;
            runOnUiThread(()->{
                if(dead||!HOME.equals(web.getUrl()))return;
                try{
                    JSONObject j=new JSONObject(request);
                    switch(j.getString("op")){
                        case "camera":capture();break;
                        case "listen":
                            if(granted(MIC))voice.listen();else requestPermissions(new String[]{MIC},12);
                            break;
                        case "speak":voice.speak(j.getString("text"),(float)Math.max(.75,Math.min(1.5,j.optDouble("rate",1))));break;
                        case "quiet":voice.stop();break;
                        case "sync":notebook.sync(j.getString("id"),j.getString("pair"),j.getJSONObject("book").toString());break;
                        case "cancel":computer.cancel();break;
                        case "ask":{
                            computer.ask(j.getString("id"),j.getString("pair"),j.getString("system"),j.getString("question"),
                                j.getString("readingId"),j.getInt("page"),j.getString("task"));
                            break;
                        }
                        case "export":
                            export=j.getString("text");
                            startActivityForResult(new Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
                                .setType("text/plain").putExtra(Intent.EXTRA_TITLE,"SolveAloud-reading.txt"),13);
                            break;
                        case "exit":finish();break;
                    }
                }catch(Exception e){event("error","This action is unavailable on your device.");}
            });
        }
    }
    @Override public void onBackPressed(){event("back","");}
    @Override protected void onPause(){
        super.onPause();voice.stop();if(camera!=null)camera.close();
        event("paused","");
    }
    @Override protected void onStop(){
        super.onStop();computer.cancel();event("stopped","");
    }
    @Override protected void onDestroy(){
        dead=true;
        notebook.close();voice.close();computer.close();io.shutdown();
        if(pending!=null)pending.onReceiveValue(null);
        web.removeJavascriptInterface("Quest");web.destroy();super.onDestroy();
    }
}
