/* Local calendar buckets avoid shifts at midnight or daylight saving changes. */
const Charts = (() => {
  'use strict';
  const day = date => Date.UTC(date.getFullYear(), date.getMonth(), date.getDate()) / 86400000;
  const dateOf = stamp => new Date(stamp * 1000);
  const offset = stamp => day(new Date()) - day(dateOf(stamp));
  const daysAgo = n => { const d = new Date(); d.setDate(d.getDate() - n); return d; };
  const dateLabel = d => d.toLocaleDateString('en-US', {month:'short', day:'numeric'});
  const palette = ['#a494ff','#57d8c4','#72baff','#f6bd7a','#ec92bf','#a0d598'];
  const sum = (list,key) => list.reduce((n,item) => n + Number(item[key] || 0), 0);
  const accuracy = list => sum(list,'total') ? Math.round(100 * sum(list,'correct') / sum(list,'total')) : null;
  const mean = list => list.length ? list.reduce((a,b) => a+b,0) / list.length : null;
  function buckets(items, n, statistic = list => list.length) {
    const bins = Array.from({length:n}, () => []);
    items.forEach(item => {
      const i = n - 1 - offset(item.at ?? item.updated);
      if (bins[i]) bins[i].push(item);
    });
    return bins.map(statistic);
  }
  // Smooth only between adjacent samples, with no overshoot or interpolation across missing values.
  function path(points) {
    let d = '';
    points.forEach(([x,y],i) => {
      if (i === 0) d += 'M'+x+','+y;
      else {
        const [px,py] = points[i-1], dx = (x-px)*.37;
        d += ' C'+(px+dx)+' '+py+' '+(x-dx)+' '+y+' '+x+' '+y;
      }
    });
    return d;
  }
  let uid = 0;
  function curve(values, color, max, width, height, fill) {
    const step = width / Math.max(values.length-1,1);
    const id = 'g' + ++uid;
    let points = [];
    let svg = '<defs><linearGradient id="'+id+'" x1="0" x2="0" y1="0" y2="1"><stop stop-color="'+color+'" stop-opacity=".27"/><stop offset="1" stop-color="'+color+'" stop-opacity=".01"/></linearGradient></defs>';
    [...values,null].forEach((v,i) => {
      if (v != null) return points.push([+(step*i).toFixed(2), +(height-height*v/max).toFixed(2)]);
      if (!points.length) return;
      const d = path(points), last = points[points.length-1];
      if (fill) svg += '<path d="'+d+' V'+height+' H'+points[0][0]+' Z" fill="url(#'+id+')"/>';
      svg += '<path d="'+d+'" fill="none" stroke="'+color+'" stroke-linecap="round" stroke-width="2.2" vector-effect="non-scaling-stroke"/>';
      if (points.length === 1) svg += '<circle cx="'+last[0]+'" cy="'+last[1]+'" r="3.3" fill="'+color+'"/>';
      points = [];
    });
    return svg;
  }
  function spark(values,color) {
    if (!values.some(v => v != null && v>0)) return '';
    return '<svg class="spark" aria-hidden="true" viewBox="-2 -3 104 42" preserveAspectRatio="none">'+curve(values,color,Math.max(...values),100,36,true)+'</svg>';
  }
  // Series names, colors and units are fixed UI strings. No vault text goes into SVG.
  function lines(series, {ceiling, unit='', labels}={}) {
    const n = series[0][1].length;
    const max = ceiling || (4 * Math.max(1,Math.ceil(Math.max(...series.flatMap(s=>s[1]))/4)));
    const ticks = Math.min(6, n-1);
    const label = i => labels ? labels[i] : dateLabel(daysAgo(n-1-i));
    let legend = '', graph = '', xaxis = '', guides = '', buttons = '';
    series.forEach(([name, values, color]) => {
      legend += '<span><i class="dot" style="--t:'+color+'"></i>'+name+'</span>';
      graph += curve(values,color,max,600,193,true);
    });
    for (let i=0; i<=4; i++) guides += '<div class="gridline" style="top:'+25*i+'%"><span>'+ +(max*(4-i)/4).toFixed(2)+unit+'</span></div>';
    for (let i=0; i<=ticks; i++) {
      const j = Math.round(i*(n-1)/ticks);
      xaxis += '<span style="left:'+(j*100/(n-1))+'%">'+label(j)+'</span>';
    }
    for (let i=0; i<n; i++) {
      const x=100*i/(n-1), span=50/(n-1);
      const desc = [label(i), ...series.map(([k,v])=> k+' '+(v[i]==null?'—':v[i]+unit))].join(' · ');
      buttons += '<button type="button" class="point" tabindex="'+(i===n-1?'0':'-1')+'" style="left:'+Math.max(0,x-span)+'%;width:'+(i===0||i===n-1?span:span*2)+'%;--pos:'+(i===0?0:i===n-1?100:50)+'%" aria-label="'+desc+'" data-tip="'+desc+'">'+
        series.filter(s=>s[1][i]!=null).map(([,v,c])=>'<i style="top:'+(100-v[i]*100/max)+'%;--t:'+c+'"></i>').join('')+'</button>';
    }
    return '<div class="legend">'+legend+'</div><div class="plot">'+guides+'<svg aria-hidden="true" viewBox="0 0 600 193" preserveAspectRatio="none">'+graph+'</svg>'+buttons+'<div class="dates">'+xaxis+'</div></div>';
  }
  function donut(groups,total) {
    let offset = 0;
    const arcs = groups.map(([name,n],i) => {
      const p = 100*n/total, gap = groups.length===1 ? 0 : Math.min(p*.15,.75);
      const arc = '<circle cx="60" cy="60" r="51" pathLength="100" stroke="'+palette[i]+'" stroke-dasharray="'+(p-gap)+' '+(100-p+gap)+'" stroke-dashoffset="-'+offset+'"/>';
      offset += p;
      return arc;
    }).join('');
    return '<div class="donut"><svg viewBox="0 0 120 120" aria-hidden="true"><circle cx="60" cy="60" r="51" stroke="#282a37"/>'+arcs+'</svg><strong>'+total+'</strong><small>Readings</small></div>';
  }
  return {dateOf,offset,daysAgo,dateLabel,palette,sum,accuracy,mean,buckets,spark,lines,donut};
})();
