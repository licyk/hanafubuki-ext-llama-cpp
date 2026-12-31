import { defineExtension, type Disposable, type ExtensionApi } from "@hanafubuki/extension-sdk";
import { defineComponent, h, ref } from "vue";
import App from "./app/App.vue";
import Settings from "./app/Settings.vue";
import Overview from "./app/Overview.vue";
import Icon from "./shared/Icon.vue";
import type { PageId } from "./app/pages";
import "./app/style.css";
const types=["io.github.licyk.llama-cpp:server"];
function page(id:PageId){return defineComponent({props:{api:{type:Object,required:true},instanceId:{type:String,required:true}},setup(props){const active=ref(id);return()=>h("div",{class:"hf-llama"},[active.value!==id?h("button",{class:"btn",onClick:()=>active.value=id},(document.documentElement.lang||navigator.language).startsWith("zh")?"返回":"Back"):null,h(App,{key:props.instanceId+":"+active.value,api:props.api as ExtensionApi,instanceId:props.instanceId,id:active.value,onChange:(id:PageId)=>active.value=id})]);}});}
export default defineExtension({activate(api){
  let slots:Disposable[]=[];
  function register(){slots.forEach(s=>s.dispose());const zh=(document.documentElement.lang||navigator.language).startsWith("zh");slots=[
    api.contribute.slot({id:"releases",slot:"management:sections",title:zh?"版本":"Versions",group:"basics",order:30,types,component:page("releases"),icon:defineComponent({setup:()=>()=>h(Icon,{name:"history"})})}),
    api.contribute.slot({id:"builds",slot:"management:sections",title:zh?"硬件与构建":"Hardware and builds",group:"runtime",order:30,types,component:page("builds"),icon:defineComponent({setup:()=>()=>h(Icon,{name:"cpu"})})}),
    api.contribute.slot({id:"models",slot:"management:sections",title:zh?"模型":"Models",group:"runtime",order:40,types,component:page("models"),icon:defineComponent({setup:()=>()=>h(Icon,{name:"database"})})}),
    api.contribute.slot({id:"overview",slot:"management:overview",types,component:Overview}),
    api.contribute.slot({id:"settings",slot:"settings:sections",title:"llama.cpp",order:10,component:Settings})
  ];}register();const observer=new MutationObserver(register);observer.observe(document.documentElement,{attributes:true,attributeFilter:["lang"]});api.onDispose(()=>{observer.disconnect();slots.forEach(s=>s.dispose());});
}});
