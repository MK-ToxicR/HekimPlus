/*!
 * charts-lite.js — tiny Chart.js-like demo helper (offline)
 * Supports: type "line" and "bar" with {labels, datasets:[{label,data}]}.
 * NOT a full Chart.js implementation. For demo UI only.
 */
(function(){
  function clamp(v,min,max){ return Math.max(min, Math.min(max, v)); }
  function getMax(arr){ return Math.max.apply(null, arr); }
  function getMin(arr){ return Math.min.apply(null, arr); }

  function drawAxes(ctx, w, h, pad){
    ctx.globalAlpha = 0.25;
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(pad, pad);
    ctx.lineTo(pad, h-pad);
    ctx.lineTo(w-pad, h-pad);
    ctx.stroke();
    ctx.globalAlpha = 1;
  }

  function Chart(ctx, config){
    this.ctx = (ctx && ctx.getContext) ? ctx.getContext("2d") : ctx;
    this.canvas = (ctx && ctx.getContext) ? ctx : (this.ctx && this.ctx.canvas);
    this.config = config || {};
    this.update();
  }
  Chart.prototype.update = function(){
    var cfg=this.config||{};
    var type=(cfg.type||"line").toLowerCase();
    var data=(cfg.data||{});
    var datasets=(data.datasets||[]);
    var labels=(data.labels||[]);
    var ctx=this.ctx;
    if(!ctx) return;
    var w=this.canvas.width, h=this.canvas.height;
    // HiDPI
    var dpr=window.devicePixelRatio||1;
    if(this.canvas.style && this.canvas.clientWidth){
      w=this.canvas.clientWidth; h=this.canvas.clientHeight||h;
      this.canvas.width = Math.floor(w*dpr);
      this.canvas.height = Math.floor(h*dpr);
      ctx.setTransform(dpr,0,0,dpr,0,0);
    }
    w=this.canvas.width/dpr; h=this.canvas.height/dpr;

    ctx.clearRect(0,0,w,h);
    var pad=28;

    drawAxes(ctx,w,h,pad);

    if(!datasets.length) return;

    // Flatten for min/max
    var all=[];
    datasets.forEach(function(ds){ (ds.data||[]).forEach(function(v){ if(typeof v==="number") all.push(v); }); });
    if(!all.length) return;

    var minV=getMin(all), maxV=getMax(all);
    if(minV===maxV){ minV-=1; maxV+=1; }
    var n=Math.max(2, labels.length || (datasets[0].data||[]).length);
    var stepX=(w-pad*2)/(n-1);

    function yScale(v){
      return (h-pad) - ((v-minV)/(maxV-minV))*(h-pad*2);
    }

    // grid
    ctx.globalAlpha = 0.12;
    ctx.beginPath();
    for(var i=0;i<4;i++){
      var yy=pad + i*((h-pad*2)/3);
      ctx.moveTo(pad, yy);
      ctx.lineTo(w-pad, yy);
    }
    ctx.stroke();
    ctx.globalAlpha=1;

    if(type==="bar"){
      var barW = clamp(stepX*0.6, 10, 32);
      datasets.forEach(function(ds, di){
        ctx.globalAlpha = 0.95;
        ctx.fillStyle = (ds.backgroundColor||"rgba(0,0,0,0.65)");
        (ds.data||[]).forEach(function(v,i){
          var x=pad + i*stepX - barW/2;
          var y=yScale(v);
          var hh=(h-pad)-y;
          ctx.fillRect(x,y,barW,hh);
        });
      });
      return;
    }

    // line
    datasets.forEach(function(ds, di){
      var arr=ds.data||[];
      ctx.lineWidth = 2.2;
      ctx.strokeStyle = (ds.borderColor||"rgba(0,0,0,0.8)");
      ctx.beginPath();
      arr.forEach(function(v,i){
        var x=pad + i*stepX;
        var y=yScale(v);
        if(i===0) ctx.moveTo(x,y); else ctx.lineTo(x,y);
      });
      ctx.stroke();

      // points
      ctx.fillStyle = (ds.pointBackgroundColor||ctx.strokeStyle);
      arr.forEach(function(v,i){
        var x=pad + i*stepX, y=yScale(v);
        ctx.beginPath(); ctx.arc(x,y,3.2,0,Math.PI*2); ctx.fill();
      });
    });

    // labels (sparse)
    ctx.globalAlpha=0.7;
    ctx.font="11px system-ui, -apple-system, Segoe UI, Roboto, Arial";
    ctx.fillStyle="currentColor";
    for(var i=0;i<labels.length;i++){
      if(i===0 || i===labels.length-1 || (labels.length<=7) || (i%3===0)){
        ctx.fillText(String(labels[i]), pad + i*stepX - 6, h-8);
      }
    }
    ctx.globalAlpha=1;
  };
  window.Chart = window.Chart || Chart;
})();
