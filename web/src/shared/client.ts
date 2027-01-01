import type { ExtensionApi } from "@hanafubuki/extension-sdk";
import type { PageId } from "../app/pages";

const TYPE = "io.github.licyk.llama-cpp:server";
type Snapshot = { instance: {id:string;configRevision:number}; install: {type:string;instanceIdentity:string;spec:Record<string,unknown>;lifecycle:{state:string}};availability:{state:string} };
type Operation = { instanceId:string; phase:string };
const done = new Set(["completed","failed","cancelled"]);

export async function nativeRpc<T>(api:ExtensionApi, method:string, payload:Record<string,unknown>):Promise<T> {
  const base = new URL(api.backend.url ?? "");
  const token = api.meta.host?.bridgeToken;
  if (base.protocol !== "http:" || base.hostname !== "127.0.0.1" || !base.port || base.username || base.password || base.pathname !== "/" || base.search || base.hash || !token) throw Error("Missing authenticated loopback backend");
  const response = await api.backend.fetch("/rpc",{method:"POST", headers:{Authorization:"Bearer "+token,"Content-Type":"application/json"},body:JSON.stringify({method,payload}),redirect:"error",cache:"no-store"});
  const data = await response.json() as {result?:T; error?:string};
  if (!response.ok || !("result" in data)) throw Error(data.error ?? "Backend unavailable");
  return data.result as T;
}

export function nativeClient(api:ExtensionApi, id:string, change:(page:PageId)=>void){
  const snapshot = async ():Promise<Snapshot> => {
    const rows = await api.instances.list() as Snapshot[];
    const current = rows.find(row=>row.instance?.id===id && row.install?.type===TYPE);
    if (!current) throw Error("Instance unavailable");
    return current;
  };
  const active = async ():Promise<boolean> => {
    const launches = await api.tauri.invoke<Operation[]>("list_instance_launches");
    return launches.some(row=>row.instanceId===id && !done.has(row.phase));
  };
  return {
    async call<T>(method:string, args?:Record<string,unknown>):Promise<T>{
      const current = await snapshot();
      const mutating = method === "download-model" || method === "delete-model";
      if (mutating && (await active() || current.install.lifecycle.state!=="ready" || current.availability.state!=="available")) throw Error("Stop the instance before managing models");
      if (method === "delete-model") {
        return await api.instances.runOperation(id,method,{...args,expectedTypeId:TYPE,expectedInstanceIdentity:current.install.instanceIdentity,expectedConfigRevision:current.instance.configRevision}) as T;
      }
      const data = await nativeRpc<T>(api,method,{...args,instanceId:id,identity:current.install.instanceIdentity,revision:current.instance.configRevision});
      if ((method==="status" || method==="models") && data && typeof data==="object") {
        const running = await active();
        Object.assign(data,{running:running || (data as {running?:boolean}).running || current.install.lifecycle.state!=="ready"});
      }
      return data;
    },
    async updateInstance(values:Record<string,unknown>, mode:"update"|"reinstall"="reinstall"){
      const current = await snapshot();
      if (await active() || current.install.lifecycle.state!=="ready" || current.availability.state!=="available") throw Error("Stop the instance before reinstalling");
      await api.tauri.invoke("start_instance_reinstall",{request:{instanceId:id,expectedInstanceIdentity:current.install.instanceIdentity,expectedConfigRevision:current.instance.configRevision,mode,recreateComponents:[],spec:{...current.install.spec,...values}}});
    },
    async openManagementSection(_path:string) { change("builds"); },
  };
}
