const {chromium}=require('playwright');
const cp=require('child_process');
const s=cp.spawn('runtime/python.exe',['-I','-B','-X','utf8','-u','app/EmoteDeck/studio.py'],{cwd:'release/EmoteDeck-R3-SessionFix',env:{...process.env,Path:'C:/Windows/System32'},windowsHide:true});
s.stderr.on('data',v=>console.log(v.toString()));
s.stdout.once('data',async v=>{
console.log(v.toString());
let b;
try{
 b=await chromium.launch({channel:'chrome',headless:true,args:['--enable-unsafe-swiftshader']});
 let p=await b.newPage();
 p.on('pageerror',e=>console.log(e.message));p.on('response',r=>{if(r.status()>=400)console.log(r.url())});
 await p.goto('http://127.0.0.1:18783/emotes.html');
 await p.waitForSelector('#deckGrid button:nth-child(9)',{timeout:12000});
 await p.click('#deckGrid button:nth-child(9)');
 console.log(await p.locator('#deckGrid').innerText(),await p.inputValue('#actionName'));
 await p.selectOption('#language','en');await p.waitForTimeout(500);
 console.log(await p.innerText('#export'),await p.isVisible('#quick'));
}finally{if(b)await b.close();s.kill()}
});

