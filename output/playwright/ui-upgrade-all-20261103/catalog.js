async(page)=>await page.evaluate(()=>{
 const router=document.querySelector('#app').__vue_app__.config.globalProperties.$router;
 return router.getRoutes().flatMap(route=>{
  const component=route.components?.default;
  const text=typeof component==='function'?String(component):component?.__file||'';
  const match=text.match(/(?:src\/)?views\/([^'"?]+\.vue)/);
  return match?[{path:route.path,name:String(route.name||''),file:match[1],title:route.meta.title||'',meta:route.meta}]:[];
 });
})
