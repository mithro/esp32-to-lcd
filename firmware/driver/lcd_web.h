/* lcd_web.h - the LCD's part of Tasmota's main page
 * SPDX-License-Identifier: Apache-2.0
 *
 * Part of https://github.com/mithro/esp32-to-lcd. It holds no values: the script asks for them at
 * "lcd", every 2 seconds, and sends there what is changed. One request at a time, always with the
 * newest value, so a slider can be moved as fast as one likes. An answer says nothing about what has
 * been moved since its request went out. */
#ifndef LCD_WEB_H
#define LCD_WEB_H

const char HTTP_LCD_PAGE[] PROGMEM = R"html(
<fieldset style='text-align:left'><legend><b>&nbsp;LCD&nbsp;</b></legend>
<label for='lcd-c'>Contrast: <b id='lcd-cv'></b></label>
<input id='lcd-c' type='range' min='0' max='100' oninput='lcdSet("c",this.value)'>
<label for='lcd-b'>Backlight brightness: <b id='lcd-bv'></b></label>
<input id='lcd-b' type='range' min='1' max='100' oninput='lcdSet("b",this.value)'>
<p><label><input id='lcd-l' type='checkbox' onchange='lcdSet("l",this.checked?1:0)'>Backlight on</label></p>
<form onsubmit='lcdText();return false'>
<label for='lcd-t1'>Text on the LCD. Leave both empty for its own screens</label>
<input id='lcd-t1' maxlength='16' placeholder='Line 1'>
<input id='lcd-t2' maxlength='16' placeholder='Line 2'>
<p><button>Show text</button></p>
</form>
<p id='lcd-now'></p>
</fieldset>
<script>
var lcdNew={},lcdBusy=0,lcdTimer;
function lcdId(i){return document.getElementById('lcd-'+i);}
function lcdSet(k,v){
  lcdNew[k]=v;
  if(k!='l'){lcdId(k+'v').textContent=v+'%';}
  lcdAsk();
}
function lcdText(){
  lcdNew.t1=lcdId('t1').value;
  lcdNew.t2=lcdId('t2').value;
  lcdAsk();
}
function lcdPut(k,v){
  if(k in lcdNew){return;}
  if(k=='l'){lcdId(k).checked=!!v;return;}
  lcdId(k).value=v;
  lcdId(k+'v').textContent=v+'%';
}
function lcdAsk(){
  if(lcdBusy){return;}
  lcdBusy=1;
  clearTimeout(lcdTimer);
  var sent=lcdNew,wait=2000,stop=new AbortController();
  var late=setTimeout(function(){stop.abort();},12000);
  lcdNew={};
  fetch('lcd?'+new URLSearchParams(sent),{signal:stop.signal}).then(function(r){
    if(!r.ok){throw r.status;}
    return r.json();
  }).then(function(j){
    j=j.Lcd;
    lcdPut('c',j.Contrast);
    lcdPut('b',j.Brightness);
    lcdPut('l',j.Backlight);
    lcdId('now').textContent=j.On?'The LCD now: '+j.State:'The LCD is off. The button above turns it on.';
    if(Object.keys(lcdNew).length){wait=0;}
  }).catch(function(){
    lcdNew=Object.assign(sent,lcdNew);
    lcdId('now').textContent='No answer from the board. Trying again.';
  }).then(function(){
    clearTimeout(late);
    lcdBusy=0;
    lcdTimer=setTimeout(lcdAsk,wait);
  });
}
lcdAsk();
</script>
)html";

#endif  // LCD_WEB_H
