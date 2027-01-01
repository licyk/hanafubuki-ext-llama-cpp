import { expect, test } from "bun:test";
import type { ExtensionApi } from "@hanafubuki/extension-sdk";
import { nativeClient, nativeRpc } from "../src/shared/client";
function fixture(url="http://127.0.0.1:12345/") {
  const requests: {path:string;init:RequestInit}[]=[];
  const commands: {name:string;value:unknown}[]=[];
  const operations: unknown[]=[];
  const launches: {instanceId:string;phase:string}[]=[];
  const row={instance:{id:"example",configRevision:4},install:{type:"io.github.licyk.llama-cpp:server",instanceIdentity:"managed-id",spec:{modelSource:"directory",version:""},lifecycle:{state:"ready"}},availability:{state:"available"}};
  const api={meta:{host:{bridgeToken:"test-token"}},backend:{url,async fetch(path:string,init:RequestInit){requests.push({path,init});return Response.json({result:{running:false}});}},instances:{async list(){return [row];},async runOperation(...args:unknown[]){operations.push(args);return {operationId:"operation",message:"deleted"};}},tauri:{async invoke(name:string,value:unknown){commands.push({name,value});return name==="list_instance_launches"?launches:{};}}} as unknown as ExtensionApi;
  return {api,requests,commands,row,launches,operations};
}
test("native RPC authenticates only to the loopback origin without redirects",async()=>{
  const f=fixture();await nativeRpc(f.api,"status",{instanceId:"example"});expect(f.requests).toHaveLength(1);
  expect(f.requests[0].path).toBe("/rpc");expect(f.requests[0].init.redirect).toBe("error");expect(new Headers(f.requests[0].init.headers).get("Authorization")).toBe("Bearer test-token");
  for(const url of ["https://127.0.0.1:1234/","http://example.test/","http://127.0.0.1:1234/redirect","http://127.0.0.1:1234/?other"]) {
    const denied=fixture(url);await expect(nativeRpc(denied.api,"status",{})).rejects.toThrow();expect(denied.requests).toHaveLength(0);
  }
});
test("management checks type, launch state, readiness and CAS identity before model action",async()=>{
  const f=fixture();const client=nativeClient(f.api,"example",()=>{});
  await client.call("delete-model",{path:"sample.gguf"});expect(f.operations).toEqual([["example","delete-model",{path:"sample.gguf",expectedTypeId:"io.github.licyk.llama-cpp:server",expectedInstanceIdentity:"managed-id",expectedConfigRevision:4}]]);expect(f.requests).toHaveLength(0);
  f.launches.push({instanceId:"example",phase:"running"});await expect(client.call("delete-model",{file:"sample.gguf"})).rejects.toThrow();expect(f.operations).toHaveLength(1);
  expect((await client.call<{running:boolean}>("status")).running).toBe(true);
  f.launches.length=0;f.row.install.lifecycle.state="deleting";await expect(client.call("download-model",{})).rejects.toThrow();
  f.row.install.lifecycle.state="ready";f.row.install.type="builtin:comfyui";await expect(client.call("status")).rejects.toThrow();
});
test("native reinstall preserves the rest of the spec and host CAS",async()=>{
  const f=fixture();await nativeClient(f.api,"example",()=>{}).updateInstance({version:"b1234"},"update");
  expect(f.commands.at(-1)).toEqual({name:"start_instance_reinstall",value:{request:{instanceId:"example",expectedInstanceIdentity:"managed-id",expectedConfigRevision:4,mode:"update",recreateComponents:[],spec:{modelSource:"directory",version:"b1234"}}}});
});
test("long model download and cancellation use the separate scoped RPC path",async()=>{
  const f=fixture(); const client=nativeClient(f.api,"example",()=>{});
  await client.call("download-model",{hfRepo:"owner/name",hfFile:"file.gguf"});
  await client.call("cancel-download-model",{taskId:"download-task"});
  expect(f.operations).toHaveLength(0);
  expect(JSON.parse(String(f.requests[0].init.body))).toEqual({method:"download-model",payload:{hfRepo:"owner/name",hfFile:"file.gguf",instanceId:"example",identity:"managed-id",revision:4}});
  expect(JSON.parse(String(f.requests[1].init.body))).toEqual({method:"cancel-download-model",payload:{taskId:"download-task",instanceId:"example",identity:"managed-id",revision:4}});
});
