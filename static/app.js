const state={indices:[],overview:null,index:null,fields:[],documents:[],page:1,size:20,total:0,filters:[],sortField:"",sortOrder:"",columnWidths:{},editingId:null,viewing:null,selectedIds:[],connections:[],activeConnection:localStorage.getItem('elasticLensActiveConnection')||''};
const $=id=>document.getElementById(id);
const escapeHtml=value=>String(value??'').replace(/[&<>'"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;',"'":'&#39;','"':'&quot;'}[c]));
async function api(url,options={}){const headers={'Content-Type':'application/json',...(options.headers||{})};if(state.activeConnection)headers['X-Elastic-Lens-Connection']=state.activeConnection;const response=await fetch(url,{...options,headers});const data=await response.json().catch(()=>({}));if(!response.ok)throw new Error(data.error||`Request failed (${response.status})`);return data}
function toast(message){$('toast').textContent=message;$('toast').classList.add('show');setTimeout(()=>$('toast').classList.remove('show'),2600)}
function bytes(value){if(!value)return '0 B';const units=['B','KB','MB','GB','TB','PB'];let n=value,i=0;while(n>=1024&&i<units.length-1){n/=1024;i++}return `${n.toFixed(i?1:0)} ${units[i]}`}
function healthClass(value){return ['green','yellow','red'].includes(value)?value:'unknown'}
async function loadOverview(){
  try{
    const data=await api('/api/overview');state.overview=data;state.indices=data.indices||[];
    $('statusDot').className='online';$('statusText').textContent='Connected';$('clusterText').textContent=data.cluster_name||'Elasticsearch';
    renderIndices();renderDashboard();if(state.index){$('pageEyebrow').textContent='INDEX EXPLORER';$('pageTitle').textContent=state.index;$('pageSubtitle').textContent='Documents and mapping-aware filters'}
  }catch(e){
    $('statusDot').className='offline';$('statusText').textContent='Disconnected';$('clusterText').textContent=e.message;
    $('dashboardStats').innerHTML=`<div class="dashboard-error">Could not load cluster overview: ${escapeHtml(e.message)}</div>`;
    $('indexList').innerHTML='<div class="empty">Unable to load indices</div>';
    $('dashboardTable').innerHTML='<div class="welcome"><h2>Could not connect to Elasticsearch</h2><p>Check your connection settings and refresh.</p></div>';
  }
}
function showDashboard(){state.index=null;$('explorerView').classList.add('hidden');$('dashboardView').classList.remove('hidden');$('pageEyebrow').textContent='CLUSTER OVERVIEW';$('pageTitle').textContent='Dashboard';$('pageSubtitle').textContent='Your Elasticsearch data at a glance.';renderIndices()}
function renderIndices(){
  $('indexCount').textContent=state.indices.length;
  const term=$('indexFilter').value.trim().toLowerCase();
  const rows=state.indices.filter(x=>x.name.toLowerCase().includes(term));
  $('indexList').innerHTML=rows.length?rows.map(x=>{
    const vectorLabel=x.has_vector===true?'Vector':x.has_vector===false?'No vector':'Unknown';
    const vectorClass=x.has_vector===true?'has-vector':x.has_vector===false?'no-vector':'vector-unknown';
    const vectorTitle=x.has_vector===true?'Vector field found in mapping':x.has_vector===false?'No vector field found in mapping':'Could not inspect this index mapping';
    return `<div class="index-entry">
      <button class="index-item ${x.name===state.index?'active':''}" data-index="${escapeHtml(x.name)}" title="${escapeHtml(x.name)}">
        <span class="index-name">${escapeHtml(x.name)}</span>
        <span class="index-meta"><span class="vector-badge ${vectorClass}" title="${vectorTitle}">${vectorLabel}</span><small>${Number(x.documents||0).toLocaleString()}</small></span>
      </button>
      <button type="button" class="index-delete" data-index-delete="${escapeHtml(x.name)}" aria-label="Delete index ${escapeHtml(x.name)}" title="Delete index">×</button>
    </div>`;
  }).join(''):'<div class="empty">No matching indices</div>';
  document.querySelectorAll('.index-item').forEach(b=>b.onclick=()=>selectIndex(b.dataset.index));
  document.querySelectorAll('[data-index-delete]').forEach(b=>b.onclick=event=>{
    event.stopPropagation();
    deleteIndex(b.dataset.indexDelete);
  });
}

async function deleteIndex(index){
  const confirmed=window.confirm(
    `Permanently delete the Elasticsearch index "${index}" and all its documents? This cannot be undone.`
  );
  if(!confirmed)return;
  try{
    await api(`/api/indices/${encodeURIComponent(index)}`,{method:'DELETE'});
    if(state.index===index)showDashboard();
    await loadOverview();
    toast(`Index "${index}" deleted`);
  }catch(error){
    toast(`Could not delete index: ${error.message}`);
  }
}

function metricValue(value){return value===null||value===undefined?'—':Number(value).toLocaleString()}
function metricBar(label,value,max,detail=''){
  const pct=max>0?Math.max(2,Math.min(100,value/max*100)):0;
  return `<div class="activity-row"><div class="activity-label"><span>${escapeHtml(label)}</span><strong>${Number(value||0).toLocaleString()}</strong></div><div class="activity-track"><span style="width:${pct}%"></span></div><small>${escapeHtml(detail)}</small></div>`;
}
function resourceCard(label,used,total,unit='bytes'){
  if(used===null||used===undefined||total===null||total===undefined||Number(total)<=0)return `<div class="resource-item"><div><span>${label}</span><strong>Unavailable</strong></div><small>Not reported by this cluster</small></div>`;
  const pct=Math.max(0,Math.min(100,Number(used)/Number(total)*100));
  return `<div class="resource-item"><div><span>${label}</span><strong>${bytes(used)} / ${bytes(total)}</strong></div><div class="resource-track"><span style="width:${pct}%"></span></div><small>${pct.toFixed(1)}% used</small></div>`;
}
function dashboardIcon(name){
  const paths={
    grid:'<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
    file:'<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6M8 13h8M8 17h8"/>',
    database:'<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 1.7 3.6 3 8 3s8-1.3 8-3V5M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"/>',
    activity:'<path d="M3 12h4l3-8 4 16 3-8h4"/>',
    upload:'<path d="M12 16V4m-5 5 5-5 5 5"/><path d="M4 17v3h16v-3"/>',
    search:'<circle cx="11" cy="11" r="7"/><path d="m20 20-4-4"/>'
  };
  return '<svg viewBox="0 0 24 24" aria-hidden="true"><g fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'+(paths[name]||paths.grid)+'</g></svg>';
}
function renderDashboard(){
  const d=state.overview;if(!d)return;
  $('pageEyebrow').textContent='CLUSTER OVERVIEW';$('pageTitle').textContent='Dashboard';$('pageSubtitle').textContent='Monitor cluster health, resources, shard allocation, and index performance.';
  const statCards=[
    ['grid','Indices',Number(d.indices_count||0).toLocaleString(),'Visible non-system indices',''],
    ['file','Documents',Number(d.documents_count||0).toLocaleString(),'Across visible indices',''],
    ['database','Storage',bytes(d.store_bytes),'Index store, including replicas',''],
    ['activity','Cluster health',(d.status||'unknown').toUpperCase(),(d.number_of_nodes||0)+' nodes · '+(d.number_of_data_nodes||0)+' data nodes',healthClass(d.status)]
  ];
  $('dashboardStats').innerHTML=statCards.map(([icon,label,value,note,tone])=>'<div class="stat"><div class="stat-top"><span class="stat-icon">'+dashboardIcon(icon)+'</span><small>'+label+'</small></div><strong class="'+tone+'">'+escapeHtml(value)+'</strong><span>'+escapeHtml(note)+'</span></div>').join('');
  $('clusterHealthBadge').className=`health-badge ${healthClass(d.status)}`;$('clusterHealthBadge').textContent=(d.status||'unknown').toUpperCase();
  $('clusterDetails').innerHTML=[
    ['Cluster',d.cluster_name||'—'],['Nodes',metricValue(d.number_of_nodes)],['Data nodes',metricValue(d.number_of_data_nodes)],['Active shards',metricValue(d.active_shards)],['Primary shards',metricValue(d.active_primary_shards)],['Unassigned shards',metricValue(d.unassigned_shards)],['Relocating',metricValue(d.relocating_shards)],['Initializing',metricValue(d.initializing_shards)]
  ].map(([k,v])=>`<div><small>${k}</small><strong>${escapeHtml(v)}</strong></div>`).join('');
  $('resourceMetrics').innerHTML=
    resourceCard('Elasticsearch storage',d.storage_total_bytes===null||d.storage_total_bytes===undefined||d.storage_available_bytes===null||d.storage_available_bytes===undefined?null:d.storage_total_bytes-d.storage_available_bytes,d.storage_total_bytes)+
    resourceCard('JVM heap',d.heap_used_bytes,d.heap_max_bytes);
  const shards=d.shard_counts||{};
  const shardRows=[
    ['Active',Number(d.active_shards??shards.active??0),'active','#20a477'],
    ['Relocating',Number(d.relocating_shards??shards.relocating??0),'relocating','#7168df'],
    ['Initializing',Number(d.initializing_shards??shards.initializing??0),'initializing','#d6a34a'],
    ['Unassigned',Number(d.unassigned_shards??shards.unassigned??0),'unassigned','#d35a66']
  ];
  const shardTotal=shardRows.reduce((sum,row)=>sum+Math.max(0,row[1]),0);
  const radius=37,circumference=2*Math.PI*radius;let offset=0;
  const segments=shardRows.map(row=>{const length=shardTotal?Math.max(0,row[1])/shardTotal*circumference:0;const segment='<circle cx="50" cy="50" r="'+radius+'" fill="none" stroke="'+row[3]+'" stroke-width="10" stroke-dasharray="'+length+' '+(circumference-length)+'" stroke-dashoffset="-'+offset+'" />';offset+=length;return segment;}).join('');
  const donut=segments||'<circle cx="50" cy="50" r="37" fill="none" stroke="#e9eee7" stroke-width="10" />';
  $('shardMetrics').innerHTML='<div class="shard-visual"><div class="shard-donut"><svg viewBox="0 0 100 100" role="img" aria-label="Shard allocation: '+shardTotal+' total shards">'+donut+'</svg><div class="shard-donut-label"><strong>'+metricValue(shardTotal)+'</strong><small>Total shards</small></div></div><div class="shard-legend">'+shardRows.map(row=>'<div class="shard-legend-row"><span class="shard-dot '+row[2]+'"></span><span>'+row[0]+'</span><strong>'+metricValue(row[1])+'</strong></div>').join('')+'</div></div>';
  const activity=[...(state.indices||[])].sort((a,b)=>(b.indexing_total||0)-(a.indexing_total||0)).slice(0,5);
  const searches=[...(state.indices||[])].sort((a,b)=>(b.search_total||0)-(a.search_total||0)).slice(0,5);
  const maxIndex=Math.max(1,...activity.map(x=>x.indexing_total||0));
  const maxSearch=Math.max(1,...searches.map(x=>x.search_total||0));
  $('activityMetrics').innerHTML=`<div class="activity-column"><h3><span class="activity-heading-icon">${dashboardIcon('upload')}</span>Indexing operations</h3>${activity.length?activity.map(x=>metricBar(x.name,x.indexing_total||0,maxIndex)).join(''):'<p class="muted">No index activity counters available.</p>'}</div><div class="activity-column"><h3><span class="activity-heading-icon"${dashboardIcon('search')}</span>Search operations</h3>${searches.length?searches.map(x=>metricBar(x.name,x.search_total||0,maxSearch)).join(''):'<p class="muted">No search counters available.</p>'}</div>`;
  $('indexTableCount').textContent=`${d.indices_count||0} indices`;
  if(!state.indices.length){$('dashboardTable').innerHTML='<div class="welcome"><h2>No indices found</h2><p>Create or connect an index to start exploring data.</p></div>';return}
  $('dashboardTable').innerHTML=`<table class="management-table"><thead><tr><th>Index</th><th>Documents</th><th>Storage</th><th>Shards</th><th>Indexing ops</th><th>Search ops</th><th>Avg query</th><th>Health</th><th>Actions</th></tr></thead><tbody>${state.indices.map(x=>`<tr><td class="index-name-cell">${escapeHtml(x.name)}${x.has_vector===true?'<span class="table-vector">Vector</span>':''}</td><td>${Number(x.documents||0).toLocaleString()}</td><td>${escapeHtml(x.size||'—')}</td><td>${x.shards===null||x.shards===undefined?'—':metricValue(x.shards)} <small class="table-subvalue">${x.primary_shards===null||x.primary_shards===undefined?'':`(${x.primary_shards} primary)`}</small></td><td>${metricValue(x.indexing_total)}</td><td>${metricValue(x.search_total)}</td><td>${x.avg_query_ms===null||x.avg_query_ms===undefined?'—':`${x.avg_query_ms} ms`}</td><td><span class="health-dot ${healthClass(x.health)}"></span>${escapeHtml(x.health||'unknown')}</td><td><div class="management-actions"><button class="secondary" data-open-index="${escapeHtml(x.name)}">Explore</button><button class="danger-quiet" data-delete-dashboard="${escapeHtml(x.name)}" aria-label="Delete ${escapeHtml(x.name)}">Delete</button></div></td></tr>`).join('')}</tbody></table>`;
  document.querySelectorAll('[data-open-index]').forEach(el=>el.onclick=e=>{e.stopPropagation();selectIndex(el.dataset.openIndex)});
  document.querySelectorAll('[data-delete-dashboard]').forEach(el=>el.onclick=e=>{e.stopPropagation();deleteIndex(el.dataset.deleteDashboard)});
}
async function selectIndex(index){
  state.index=index;state.page=1;state.filters=[];state.sortField="";state.sortOrder="";renderIndices();
  $('dashboardView').classList.add('hidden');$('explorerView').classList.remove('hidden');
  $('pageEyebrow').textContent='INDEX EXPLORER';$('pageTitle').textContent=index;$('pageSubtitle').textContent='Loading mapping and documents…';
  ['fieldSelect','searchInput','searchButton','addButton','filterField','filterOperator','filterValue','addFilter'].forEach(id=>$(id).disabled=false);
  try{state.fields=await api(`/api/indices/${encodeURIComponent(index)}/fields`);renderFields();await loadDocuments()}catch(e){showTableError(e.message)}
}
function fieldOptions(fields,{includeType=true}={}){
  const groups=[['Document fields',fields.filter(f=>!f.name.startsWith('metadata.'))],['Metadata fields',fields.filter(f=>f.name.startsWith('metadata.'))]];
  return groups.filter(([,items])=>items.length).map(([label,items])=>`<optgroup label="${label}">${items.map(f=>{const shortName=f.name.startsWith('metadata.')?f.name.slice(9):f.name;return `<option value="${escapeHtml(f.name)}">${escapeHtml(shortName)}${includeType?` · ${escapeHtml(f.type)}`:''}</option>`}).join('')}</optgroup>`).join('');
}
function renderFields(){
  const searchable=state.fields.filter(f=>f.searchable);
  $('fieldSelect').innerHTML='<option value="_all">All fields</option>'+fieldOptions(searchable);
  $('filterField').innerHTML='<option value="">Select a field…</option>'+fieldOptions(searchable);
  $('fieldChips').innerHTML=`<span class="field-summary">${state.fields.length} mapped fields available</span>`;
  $('aggregationField').innerHTML='<option value="">Select field…</option>'+fieldOptions(state.fields,{includeType:true});
  $('runAggregation').disabled=!state.fields.length;
  updateAggregationControls();
  $('pageSubtitle').textContent=`${state.fields.length} mapped fields · ${state.indices.find(i=>i.name===state.index)?.documents?.toLocaleString()||0} documents`;
  updateOperatorOptions();
}
function selectedFilterField(){return state.fields.find(f=>f.name===$('filterField').value)}
function updateOperatorOptions(){
  const f=selectedFilterField();const ops=[];
  if(f){
    if(['text','match_only_text','search_as_you_type'].includes(f.type)){if(f.supports_exact)ops.push(['eq','Equals']);ops.push(['contains','Contains words'],['phrase','Exact phrase'])}
    else if(['byte','short','integer','long','unsigned_long','half_float','float','double','scaled_float','date','date_nanos'].includes(f.type)){ops.push(['eq','Equals'],['gt','Greater than'],['gte','Greater than or equal'],['lt','Less than'],['lte','Less than or equal'])}
    else ops.push(['eq','Equals']);
    ops.push(['exists','Exists'],['missing','Is missing']);
  }
  $('filterOperator').innerHTML=ops.map(([v,l])=>`<option value="${v}">${l}</option>`).join('');
  $('filterOperator').disabled=!f;$('filterValue').disabled=!f;
  $('filterValue').placeholder=f&&['exists','missing'].includes(ops[0]?.[0])?'No value needed':'Enter a value…';
  $('addFilter').disabled=!f;
  const op=$('filterOperator').value;$('filterValue').disabled=!f||['exists','missing'].includes(op);
}
function addCurrentFilter(){
  const field=$('filterField').value,operator=$('filterOperator').value,value=$('filterValue').value.trim();
  if(!field){toast('Select a field first');return}
  if(!['exists','missing'].includes(operator)&&!value){toast('Enter a value for this filter');return}
  if(state.filters.length>=20){toast('You can add up to 20 filters');return}
  let parsedValue=null;try{if(!['exists','missing'].includes(operator))parsedValue=coerceValue(selectedFilterField(),value)}catch(e){toast(e.message);return}state.filters.push({field,operator,value:parsedValue});
  state.page=1;$('filterValue').value='';renderActiveFilters();loadDocuments();
}
function coerceValue(field,value){
  if(field.type==='boolean'){if(!['true','false'].includes(value.toLowerCase()))throw new Error('Boolean values must be true or false');return value.toLowerCase()==='true'}
  if(['long','unsigned_long'].includes(field.type))return value;
  if(['byte','short','integer','half_float','float','double','scaled_float'].includes(field.type)){const n=Number(value);if(!Number.isFinite(n))throw new Error('Enter a valid number for this field');return n}
  return value;
}
function renderActiveFilters(){
  $('activeFilters').innerHTML=state.filters.length?state.filters.map((f,i)=>`<span class="filter-pill"><span>${escapeHtml(f.field)} <b>${escapeHtml(f.operator)}</b> ${f.value===null?'':escapeHtml(f.value)}</span><button type="button" data-remove-filter="${i}" aria-label="Remove filter">×</button></span>`).join(''):'<span class="muted">No filters applied</span>';
  document.querySelectorAll('[data-remove-filter]').forEach(b=>b.onclick=()=>{state.filters.splice(Number(b.dataset.removeFilter),1);state.page=1;renderActiveFilters();loadDocuments()});
}
async function loadDocuments(){
  if(!state.index)return;
  const params=new URLSearchParams({page:state.page,size:state.size,q:$('searchInput').value,field:$('fieldSelect').value,sort_field:state.sortField,sort_order:state.sortOrder||"asc",filters:JSON.stringify(state.filters),filter_logic:$('filterLogic').value});
  try{const data=await api(`/api/indices/${encodeURIComponent(state.index)}/documents?${params}`);Object.assign(state,{documents:data.documents,total:data.total,selectedIds:[]});renderStats();renderTable()}catch(e){showTableError(e.message)}
}
function renderStats(){
  const idx=state.indices.find(x=>x.name===state.index)||{};
  $('stats').innerHTML=[['Documents',Number(idx.documents??state.total).toLocaleString()],['Mapped fields',state.fields.length],['Storage',idx.size||'—'],['Index health',(idx.health||'unknown').toUpperCase()]].map(([a,b])=>`<div class="stat"><small>${a}</small><strong>${escapeHtml(b)}</strong></div>`).join('');
}
function display(v){if(v===null||v===undefined)return '—';if(typeof v==='object')return JSON.stringify(v);return String(v)}
function sourceValue(source,path){
  return path.split('.').reduce((value,key)=>value==null?undefined:value[key],source);
}
function columnWidthKey(field){return `${state.index}:${field}`}
function applyColumnResize(table){
  table.querySelectorAll('[data-resize-column]').forEach(handle=>{
    handle.onpointerdown=event=>{
      event.preventDefault();
      const column=table.querySelector(`col[data-column="${CSS.escape(handle.dataset.resizeColumn)}"]`);
      if(!column)return;
      const startX=event.clientX,startWidth=column.getBoundingClientRect().width;
      handle.setPointerCapture(event.pointerId);
      const move=moveEvent=>{
        const width=Math.max(110,Math.min(720,startWidth+moveEvent.clientX-startX));
        column.style.width=`${width}px`;
        state.columnWidths[columnWidthKey(handle.dataset.resizeColumn)]=width;
      };
      const stop=()=>{
        handle.removeEventListener('pointermove',move);
        handle.removeEventListener('pointerup',stop);
        handle.removeEventListener('pointercancel',stop);
      };
      handle.addEventListener('pointermove',move);
      handle.addEventListener('pointerup',stop);
      handle.addEventListener('pointercancel',stop);
    };
  });
}
function sortByColumn(field){
  const info=state.fields.find(item=>item.name===field);
  if(!info||!info.sortable)return;
  if(state.sortField!==field){state.sortField=field;state.sortOrder='asc'}
  else if(state.sortOrder==='asc')state.sortOrder='desc';
  else{state.sortField='';state.sortOrder=''}
  state.page=1;
  loadDocuments();
}
function renderTable(){
  if(!state.documents.length){
    $('tableWrap').innerHTML='<div class="welcome"><div class="welcome-icon">∅</div><h2>No documents match</h2><p>Try changing or clearing your search and filters.</p></div>';
  }else{
    const fieldNames=state.fields.map(field=>field.name);
    const columns=['_select','_id',...fieldNames,'_actions'];
    const colgroup=`<colgroup>${columns.map(field=>{
      const saved=field==='_actions'?150:field==='_select'?48:state.columnWidths[columnWidthKey(field)]|| (field==='_id'?190:220);
      return `<col data-column="${escapeHtml(field)}" style="width:${saved}px">`;
    }).join('')}</colgroup>`;
    const headers=`<th class="selection-column"></th><th class="id-column"><span>_id</span><i class="column-resizer" data-resize-column="_id" aria-label="Resize _id column"></i></th>${state.fields.map(field=>{
      const active=state.sortField===field.name;
      const indicator=active?(state.sortOrder==='asc'?'↑ ASC':'↓ DESC'):'↕';
      const sortable=!!field.sortable;
      return `<th class="${sortable?'sortable-column':'mapped-column'}" aria-sort="${active?(state.sortOrder==='asc'?'ascending':'descending'):'none'}"><button type="button" class="column-sort" data-sort-column="${escapeHtml(field.name)}" ${sortable?'':'disabled'} title="${sortable?'Sort by '+escapeHtml(field.name):'This field is not sortable in the current mapping'}"><span>${escapeHtml(field.name)}</span><span class="sort-indicator">${indicator}</span></button><i class="column-resizer" data-resize-column="${escapeHtml(field.name)}" aria-label="Resize ${escapeHtml(field.name)} column"></i></th>`;
    }).join('')}<th class="actions-column">Actions</th>`;
    const rows=state.documents.map((doc,i)=>`<tr><td class="selection-cell"><input type="checkbox" data-select-document="${escapeHtml(doc._id)}" aria-label="Select document ${escapeHtml(doc._id)}"></td><td class="id-cell" title="${escapeHtml(doc._id)}">${escapeHtml(doc._id)}</td>${state.fields.map(field=>{
      const value=display(sourceValue(doc._source,field.name));
      return `<td title="${escapeHtml(value)}">${escapeHtml(value)}</td>`;
    }).join('')}<td><div class="actions"><button class="secondary" data-view="${i}">View</button><button data-edit="${i}">Edit</button><button class="delete" data-delete="${i}">Delete</button></div></td></tr>`).join('');
    $('tableWrap').innerHTML=`<div class="bulk-toolbar"><label><input id="selectAllDocuments" type="checkbox" aria-label="Select all documents on this page"> Select page</label><span id="selectedDocumentCount">0 selected</span><div><button type="button" class="secondary" id="exportSelectedJson" disabled>Export JSON</button><button type="button" class="secondary" id="exportSelectedCsv" disabled>Export CSV</button><button type="button" class="danger-quiet" id="deleteSelectedDocuments" disabled>Delete selected</button></div></div><table class="documents-table">${colgroup}<thead><tr>${headers}</tr></thead><tbody>${rows}</tbody></table>`;
    const table=$('tableWrap').querySelector('table');
    applyColumnResize(table);
    table.querySelectorAll('[data-sort-column]').forEach(button=>button.onclick=()=>sortByColumn(button.dataset.sortColumn));
    const selectAll=()=>{const checked=$('selectAllDocuments').checked;table.querySelectorAll('[data-select-document]').forEach(box=>{box.checked=checked});state.selectedIds=checked?state.documents.map(doc=>doc._id):[];updateBulkToolbar()};
    $('selectAllDocuments').onchange=selectAll;
    table.querySelectorAll('[data-select-document]').forEach(box=>box.onchange=()=>{const id=box.dataset.selectDocument;if(box.checked&&!state.selectedIds.includes(id))state.selectedIds.push(id);if(!box.checked)state.selectedIds=state.selectedIds.filter(item=>item!==id);$('selectAllDocuments').checked=state.documents.length>0&&state.selectedIds.length===state.documents.length;updateBulkToolbar()});
    $('exportSelectedJson').onclick=()=>exportSelectedDocuments('json');
    $('exportSelectedCsv').onclick=()=>exportSelectedDocuments('csv');
    $('deleteSelectedDocuments').onclick=deleteSelectedDocuments;
    document.querySelectorAll('[data-view]').forEach(b=>b.onclick=()=>openViewer(state.documents[+b.dataset.view]));
    document.querySelectorAll('[data-edit]').forEach(b=>b.onclick=()=>openEditor(state.documents[+b.dataset.edit]));
    document.querySelectorAll('[data-delete]').forEach(b=>b.onclick=()=>removeDocument(state.documents[+b.dataset.delete]));
  }
  $('pagination').classList.remove('hidden');const first=state.total?(state.page-1)*state.size+1:0,last=Math.min(state.page*state.size,state.total);
  $('resultCount').textContent=`Showing ${first.toLocaleString()}–${last.toLocaleString()} of ${state.total.toLocaleString()} documents`;
  $('pageNumber').textContent=`Page ${state.page} of ${Math.max(1,Math.ceil(state.total/state.size))}`;
  $('prevButton').disabled=state.page<=1;$('nextButton').disabled=state.page*state.size>=state.total;
}
function showTableError(message){$('tableWrap').innerHTML=`<div class="welcome"><div class="welcome-icon">!</div><h2>Could not load data</h2><p>${escapeHtml(message)}</p></div>`}
function openViewer(doc){state.viewing=doc;$('viewTitle').textContent=`Document ${doc._id}`;$('viewJson').textContent=JSON.stringify({_id:doc._id,_source:doc._source},null,2);$('viewDialog').showModal()}
function openEditor(doc=null){state.editingId=doc?doc._id:null;$('dialogMode').textContent=doc?'EDIT DOCUMENT':'NEW DOCUMENT';$('dialogTitle').textContent=doc?'Edit document':'Add a document';$('documentId').value=doc?doc._id:'';$('documentId').disabled=!!doc;$('documentJson').value=JSON.stringify(doc?doc._source:{},null,2);$('editorError').textContent='';$('editorDialog').showModal()}
async function saveDocument(event){event.preventDefault();let document;try{document=JSON.parse($('documentJson').value);if(!document||Array.isArray(document)||typeof document!=='object')throw new Error('Enter a JSON object.')}catch(e){$('editorError').textContent=`Invalid JSON: ${e.message}`;return}try{const editing=state.editingId!==null;const url=editing?`/api/indices/${encodeURIComponent(state.index)}/documents/${encodeURIComponent(state.editingId)}`:`/api/indices/${encodeURIComponent(state.index)}/documents`;await api(url,{method:editing?'PUT':'POST',body:JSON.stringify({id:$('documentId').value,document})});$('editorDialog').close();toast(editing?'Document updated':'Document added');await loadOverview();await loadDocuments()}catch(e){$('editorError').textContent=e.message}}
async function removeDocument(doc){if(!confirm(`Delete document "${doc._id}"? This cannot be undone.`))return;try{await api(`/api/indices/${encodeURIComponent(state.index)}/documents/${encodeURIComponent(doc._id)}`,{method:'DELETE'});toast('Document deleted');await loadOverview();await loadDocuments()}catch(e){toast(e.message)}}
$('indexFilter').oninput=renderIndices;$('homeButton').onclick=showDashboard;$('homeButton').onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();showDashboard()}};
$('refreshButton').onclick=async()=>{await loadOverview();if(state.index)await loadDocuments();toast('Cluster data refreshed')};
$('searchButton').onclick=()=>{state.page=1;loadDocuments()};
$('searchInput').onkeydown=e=>{if(e.key==='Enter')$('searchButton').click()};
$('fieldSelect').onchange=()=>{$('searchInput').placeholder=$('fieldSelect').value==='_all'?'Search all fields…':`Search in ${$('fieldSelect').value}…`};
$('filterField').onchange=updateOperatorOptions;
$('filterOperator').onchange=()=>{$('filterValue').disabled=['exists','missing'].includes($('filterOperator').value);};
$('filterValue').onkeydown=e=>{if(e.key==='Enter')addCurrentFilter()};
$('addFilter').onclick=addCurrentFilter;
$('clearFilters').onclick=()=>{state.filters=[];state.page=1;renderActiveFilters();loadDocuments()};
$('filterLogic').onchange=()=>{state.page=1;loadDocuments()};
$('addButton').onclick=()=>openEditor();
$('editorForm').onsubmit=saveDocument;
$('prevButton').onclick=()=>{state.page--;loadDocuments()};
$('nextButton').onclick=()=>{state.page++;loadDocuments()};
const closeViewer=()=>{$('viewDialog').close();state.viewing=null};
$('closeView').onclick=closeViewer;$('closeViewBottom').onclick=closeViewer;
$('viewDialog').onclick=e=>{if(e.target===$('viewDialog'))closeViewer()};
$('copyView').onclick=async()=>{await navigator.clipboard.writeText($('viewJson').textContent);toast('JSON copied')};
$('editFromView').onclick=()=>{const doc=state.viewing;closeViewer();openEditor(doc)};
loadOverview();


function setupSidebarResize() {
  const handle = $('sidebarResizer');
  if (!handle) return;
  const root = document.documentElement;
  const savedWidth = Number(localStorage.getItem('elasticLensSidebarWidth'));
  const applyWidth = width => {
    const maxWidth = Math.min(520, window.innerWidth * 0.55);
    const nextWidth = Math.max(210, Math.min(maxWidth, width));
    root.style.setProperty('--sidebar-width', `${nextWidth}px`);
    localStorage.setItem('elasticLensSidebarWidth', String(Math.round(nextWidth)));
  };
  if (Number.isFinite(savedWidth) && savedWidth >= 210) applyWidth(savedWidth);
  let startX = 0;
  let startWidth = 0;
  handle.addEventListener('pointerdown', event => {
    if (window.matchMedia('(max-width: 900px)').matches) return;
    event.preventDefault();
    startX = event.clientX;
    startWidth = document.querySelector('.sidebar').getBoundingClientRect().width;
    handle.classList.add('dragging');
    handle.setPointerCapture(event.pointerId);
  });
  handle.addEventListener('pointermove', event => {
    if (!handle.hasPointerCapture(event.pointerId)) return;
    applyWidth(startWidth + event.clientX - startX);
  });
  const stopResize = () => handle.classList.remove('dragging');
  handle.addEventListener('pointerup', stopResize);
  handle.addEventListener('pointercancel', stopResize);
  handle.addEventListener('keydown', event => {
    if (!['ArrowLeft', 'ArrowRight'].includes(event.key)) return;
    event.preventDefault();
    const current = document.querySelector('.sidebar').getBoundingClientRect().width;
    applyWidth(current + (event.key === 'ArrowRight' ? 12 : -12));
  });
}
setupSidebarResize();


// Multi-cluster connection profiles. Only the selected profile ID is kept in
// browser storage; connection credentials remain encrypted in the server DB.
async function loadConnections(){
  try{
    state.connections=await api('/api/connections');
    const select=$('connectionSelect');
    const available=state.connections.some(item=>item.id===state.activeConnection);
    const invalidSelection=!!state.activeConnection&&!available;
    if(invalidSelection){state.activeConnection='';localStorage.removeItem('elasticLensActiveConnection')}
    select.innerHTML='<option value="">Default (.env)</option>'+state.connections.map(item=>`<option value="${escapeHtml(item.id)}">${escapeHtml(item.name)} — ${escapeHtml(item.url)}</option>`).join('');
    select.value=state.activeConnection;
    $('removeConnectionButton').classList.toggle('hidden',!state.activeConnection);
    $('testConnectionButton').classList.toggle('hidden',!state.activeConnection);
    if(invalidSelection)await loadOverview();
  }catch(error){toast(`Could not load connections: ${error.message}`)}
}
$('connectionSelect').onchange=async()=>{
  state.activeConnection=$('connectionSelect').value;
  if(state.activeConnection)localStorage.setItem('elasticLensActiveConnection',state.activeConnection);
  else localStorage.removeItem('elasticLensActiveConnection');
  state.index=null;state.page=1;state.filters=[];state.sortField='';state.sortOrder='';
  showDashboard();await loadOverview();
};
$('addConnectionButton').onclick=()=>{
  $('connectionError').textContent='';
  $('connectionForm').reset();
  $('connectionApiKeyWrap').classList.add('hidden');
  $('connectionBasicWrap').classList.add('hidden');
  $('connectionDialog').showModal();
};
// Import only recognized Elasticsearch settings from a dotenv-style file.
// Values are parsed as text; the file is never executed or uploaded.
function parseElasticEnv(source){
  const values={};
  for(const rawLine of source.split(/\r?\n/)){
    const line=rawLine.trim();
    if(!line||line.startsWith('#'))continue;
    const match=line.match(/^(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$/);
    if(!match)continue;
    let value=match[2].trim();
    if((value.startsWith('"')&&value.endsWith('"'))||(value.startsWith("'")&&value.endsWith("'"))){
      value=value.slice(1,-1);
    }else{
      value=value.replace(/\s+#.*$/,'').trim();
    }
    values[match[1].toUpperCase()]=value;
  }
  const first=(keys)=>{for(const key of keys){if(values[key])return values[key]}return ''};
  let url=first(['ELASTICSEARCH_URL','ELASTICSEARCH_HOSTS','ELASTICSEARCH_ENDPOINT','ELASTICSEARCH_NODE','ES_URL','ELASTIC_URL','OPENSEARCH_URL']);
  if(url.startsWith('[')){try{const parsed=JSON.parse(url);if(Array.isArray(parsed))url=parsed[0]||''}catch(_){}}
  url=url.split(/[;,]/)[0].trim();
  const apiKey=first(['ELASTICSEARCH_API_KEY','ELASTICSEARCH_APIKEY','ES_API_KEY','ELASTIC_API_KEY']);
  const username=first(['ELASTICSEARCH_USERNAME','ELASTICSEARCH_USER','ES_USERNAME','ES_USER','ELASTIC_USER']);
  const password=first(['ELASTICSEARCH_PASSWORD','ES_PASSWORD','ELASTIC_PASSWORD']);
  if(!url)throw new Error('No Elasticsearch URL found. Add ELASTICSEARCH_URL or ES_URL to the file.');
  try{const parsed=new URL(url);if(!['http:','https:'].includes(parsed.protocol))throw new Error();}catch(_){throw new Error('The detected Elasticsearch URL is invalid. Use an http:// or https:// URL.')}
  if(apiKey)return {url,auth:'api_key',apiKey};
  if(username||password){
    if(!username||!password)throw new Error('Both Elasticsearch username and password are required for basic authentication.');
    return {url,auth:'basic',username,password};
  }
  return {url,auth:'none'};
}
$('toggleEnvImport').onclick=()=>{
  $('envImportPanel').classList.toggle('hidden');
  $('envImportError').textContent='';
};
$('parseEnvButton').onclick=async()=>{
  const file=$('envFileInput').files[0];
  let source=$('envTextInput').value;
  try{
    if(file)source=await file.text();
    if(!source.trim())throw new Error('Choose a .env file or paste its contents first.');
    const detected=parseElasticEnv(source);
    $('connectionUrl').value=detected.url;
    $('connectionAuth').value=detected.auth;
    $('connectionApiKey').value=detected.apiKey||'';
    $('connectionUsername').value=detected.username||'';
    $('connectionPassword').value=detected.password||'';
    $('connectionApiKeyWrap').classList.toggle('hidden',detected.auth!=='api_key');
    $('connectionBasicWrap').classList.toggle('hidden',detected.auth!=='basic');
    if(!$('connectionName').value.trim()){
      const filename=file?.name?.replace(/^\.env(?:[.-]?)/i,'').replace(/\.[^.]+$/,'').replace(/[-_]+/g,' ').trim();
      $('connectionName').value=filename?filename.replace(/\b\w/g,c=>c.toUpperCase()):'Imported cluster';
    }
    $('envImportError').textContent='';
    $('envImportPanel').classList.add('hidden');
    toast('Elasticsearch settings detected. Review them before saving.');
  }catch(error){$('envImportError').textContent=error.message}
};
$('envFileInput').onchange=async()=>{
  const file=$('envFileInput').files[0];
  if(!file)return;
  try{$('envTextInput').value=await file.text();$('envImportError').textContent='';}
  catch(error){$('envImportError').textContent='Could not read this file.'}
};
$('connectionAuth').onchange=()=>{
  const auth=$('connectionAuth').value;
  $('connectionApiKeyWrap').classList.toggle('hidden',auth!=='api_key');
  $('connectionBasicWrap').classList.toggle('hidden',auth!=='basic');
};
$('testNewConnectionButton').onclick=async()=>{
  const auth=$('connectionAuth').value;
  const payload={name:$('connectionName').value.trim()||'Connection test',url:$('connectionUrl').value.trim(),auth_type:auth};
  if(auth==='api_key')payload.api_key=$('connectionApiKey').value;
  if(auth==='basic'){payload.username=$('connectionUsername').value;payload.password=$('connectionPassword').value}
  const result=$('connectionTestResult');
  result.textContent='Testing…';result.className='';
  try{
    const tested=await api('/api/connections/test',{method:'POST',body:JSON.stringify(payload)});
    result.textContent='Connected to '+(tested.cluster||'Elasticsearch')+(tested.version?' · v'+tested.version:'');
    result.className='success';
  }catch(error){result.textContent=error.message;result.className='error'}
};
$('connectionForm').onsubmit=async event=>{
  event.preventDefault();
  const auth=$('connectionAuth').value;
  const payload={name:$('connectionName').value.trim(),url:$('connectionUrl').value.trim(),auth_type:auth};
  if(auth==='api_key')payload.api_key=$('connectionApiKey').value;
  if(auth==='basic'){payload.username=$('connectionUsername').value;payload.password=$('connectionPassword').value}
  try{
    const created=await api('/api/connections',{method:'POST',body:JSON.stringify(payload)});
    state.activeConnection=created.id;
    localStorage.setItem('elasticLensActiveConnection',created.id);
    $('connectionDialog').close();
    await loadConnections();
    $('connectionSelect').value=created.id;
    showDashboard();await loadOverview();
    toast('Connection profile saved');
  }catch(error){$('connectionError').textContent=error.message}
};
loadConnections();


// Bulk document selection, export and deletion.
function updateBulkToolbar(){
  const count=state.selectedIds.length;
  const label=$('selectedDocumentCount');
  if(label)label.textContent=count+' selected';
  ['exportSelectedJson','exportSelectedCsv','deleteSelectedDocuments'].forEach(id=>{const button=$(id);if(button)button.disabled=count===0});
}
async function deleteSelectedDocuments(){
  const ids=[...state.selectedIds];
  if(!ids.length)return;
  if(!confirm('Permanently delete '+ids.length+' selected document(s) from "'+state.index+'"? This cannot be undone.'))return;
  try{
    const result=await api('/api/indices/'+encodeURIComponent(state.index)+'/bulk-documents/delete',{method:'POST',body:JSON.stringify({ids})});
    toast(result.deleted+' document(s) deleted'+(result.errors.length?'; '+result.errors.length+' failed':''));
    state.selectedIds=[];await loadOverview();await loadDocuments();
  }catch(error){toast('Bulk delete failed: '+error.message)}
}
async function exportSelectedDocuments(format){
  const ids=[...state.selectedIds];if(!ids.length)return;
  try{
    const headers={'Content-Type':'application/json'};
    if(state.activeConnection)headers['X-Elastic-Lens-Connection']=state.activeConnection;
    const response=await fetch('/api/indices/'+encodeURIComponent(state.index)+'/export-documents?format='+format,{method:'POST',headers,body:JSON.stringify({ids})});
    if(!response.ok){const error=await response.json().catch(()=>({}));throw new Error(error.error||'Export failed ('+response.status+')')}
    const blob=await response.blob(),url=URL.createObjectURL(blob),link=document.createElement('a');
    link.href=url;link.download=state.index+'-documents.'+format;document.body.appendChild(link);link.click();link.remove();URL.revokeObjectURL(url);
    toast('Exported '+ids.length+' document(s) as '+format.toUpperCase());
  }catch(error){toast(error.message)}
}

// Mapping-aware aggregation explorer.
function updateAggregationControls(){
  const type=$('aggregationType')?.value;
  $('aggregationInterval').classList.toggle('hidden',type!=='date_histogram');
}
$('aggregationType').onchange=updateAggregationControls;
$('runAggregation').onclick=async()=>{
  const field=$('aggregationField').value,type=$('aggregationType').value;
  if(!field){toast('Select a mapped field');return}
  $('aggregationResult').innerHTML='<span class="muted">Running aggregation…</span>';
  const spec={name:'result',type,field,size:12,interval:$('aggregationInterval').value};
  try{
    const result=await api('/api/indices/'+encodeURIComponent(state.index)+'/aggregations',{method:'POST',body:JSON.stringify({aggregations:[spec],query:$('searchInput').value,search_field:$('fieldSelect').value})});
    renderAggregationResult(result,type);
  }catch(error){$('aggregationResult').innerHTML='<p class="error">'+escapeHtml(error.message)+'</p>'}
};
function renderAggregationResult(result,type){
  const root=$('aggregationResult'),data=result.aggregations?.result||{};
  if(type==='stats'){
    root.innerHTML='<div class="aggregation-summary">'+[['Count',data.count],['Min',data.min],['Average',data.avg],['Max',data.max],['Sum',data.sum]].map(([label,value])=>'<div><small>'+label+'</small><strong>'+(value===null||value===undefined?'—':Number(value).toLocaleString())+'</strong></div>').join('')+'</div><p class="aggregation-total">'+Number(result.total).toLocaleString()+' matching documents</p>';
    return;
  }
  if(type==='cardinality'){
    root.innerHTML='<div class="aggregation-summary"><div><small>Unique values (estimate)</small><strong>'+Number(data.value||0).toLocaleString()+'</strong></div></div><p class="aggregation-total">'+Number(result.total).toLocaleString()+' matching documents</p>';
    return;
  }
  const buckets=data.buckets||[];
  if(!buckets.length){root.innerHTML='<span class="muted">No buckets returned for this field.</span>';return}
  const max=Math.max(1,...buckets.map(bucket=>Number(bucket.doc_count||0)));
  root.innerHTML='<div class="aggregation-chart">'+buckets.map(bucket=>{
    const label=type==='date_histogram'?new Date(bucket.key_as_string||bucket.key).toLocaleDateString():String(bucket.key);
    const count=Number(bucket.doc_count||0);
    return '<div class="aggregation-bar-row"><span title="'+escapeHtml(label)+'">'+escapeHtml(label)+'</span><div><i style="width:'+Math.max(1,count/max*100)+'%"></i></div><strong>'+count.toLocaleString()+'</strong></div>';
  }).join('')+'</div><p class="aggregation-total">'+Number(result.total).toLocaleString()+' matching documents · '+buckets.length+' buckets</p>';
}


$('removeConnectionButton').onclick=async()=>{
  const id=state.activeConnection,profile=state.connections.find(item=>item.id===id);
  if(!id||!confirm('Remove saved connection "'+(profile?.name||id)+'"? This deletes its stored credentials.'))return;
  try{
    await api('/api/connections/'+id,{method:'DELETE'});
    state.activeConnection='';localStorage.removeItem('elasticLensActiveConnection');
    await loadConnections();showDashboard();await loadOverview();toast('Connection removed');
  }catch(error){toast(error.message)}
};

$('testConnectionButton').onclick=async()=>{
  if(!state.activeConnection)return;
  const button=$('testConnectionButton');button.disabled=true;button.textContent='Testing…';
  try{
    const result=await api('/api/connections/'+state.activeConnection+'/test',{method:'POST'});
    toast('Connected to '+(result.cluster||'Elasticsearch')+' · '+(result.version||'version unknown'));
  }catch(error){toast('Connection test failed: '+error.message)}
  finally{button.disabled=false;button.textContent='Test selected connection'}
};

$('collectMetricsButton').onclick=async()=>{
  const button=$('collectMetricsButton');button.disabled=true;button.textContent='Collecting…';
  try{await api('/api/monitoring/collect',{method:'POST'});await loadMonitoring();toast('Monitoring snapshot saved')}
  catch(error){toast('Could not collect metrics: '+error.message)}
  finally{button.disabled=false;button.textContent='Collect now'}
};
