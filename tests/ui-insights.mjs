import assert from "node:assert/strict";
import {combined} from "../www/ui-insights.js";
const clients = {a:{rows:[1,2]}, b:{rows:[3]}};
assert.deepEqual(combined(clients, ""), [1,2,3]);
assert.deepEqual(combined(clients, "b"), [3]);
import {context, observe, prune, guidance, pageFor, initialData} from "../www/ui-insights.js";
assert.equal(initialData().enabled,true);
assert.equal(pageFor({}, "/config/entities"),"config/entities");
assert.equal(pageFor({}, "/config/devices/"),"config/devices");
assert.equal(pageFor({}, "/config/devices/dashboard"),"config/devices");
const device = "a".repeat(32);
assert.equal(pageFor({}, "/config/devices/device/"+device),"Device/"+device);
assert.equal(pageFor({}, "/config/devices/device/private"),"");
assert.equal(pageFor({}, "/config/users"),"");
assert.equal(pageFor({panels:{home:{component_name:"lovelace"}}},"/home/rooms"),"home/rooms");
const now = Date.UTC(2026,11,29,12);
const day = 86400000;
const hass = {user:{is_owner:false}, states:{
  "input_boolean.trip":{state:"on"},
  "input_boolean.guest_mode":{state:"on"},
  "media_player.test":{state:"playing",attributes:{title:"private"}},
  "light.test":{state:"on"}
}};
const data = {enabled:true, purpose:"Work", rows:[]};
const tap = at => observe(data,hass,"Control","light.test",at);
tap(now);
hass.user.is_owner = true;
data.enabled = false;
tap(now);
data.enabled = true;
observe(data,hass,"Detail","missing.entity",now);
assert.equal(data.rows.length,0);
for (const name of ["Work","Personal","Curling"])
  assert.deepEqual(context(hass,name,now),["Winter",name+" trip","Guests","Media"]);
for (const [i, season] of ["Winter","Spring","Summer","Fall"].entries())
  assert.equal(context(hass,"Work",Date.UTC(2026,i*3,1))[0],season);
for (const offset of [30,29,2,1,0,0]) tap(now-offset*day);
prune(data,now);
assert.equal(data.rows.length,4);
assert.match(guidance(data.rows),/× 5 on 4d — Consider a quick control/);
assert.match(guidance(data.rows),/Review privacy first/);
assert.match(guidance(data.rows),/between meetings/);
assert.doesNotMatch(JSON.stringify(data),/private/);
hass.states["input_boolean.trip"].state="off";
observe(data,hass,"Detail","light.test",now);
assert.equal(data.purpose,"Unclassified");
assert.match(guidance(data.rows),/Gather more days/);
assert.equal(prune(data,now+30*day).rows.length,0);
