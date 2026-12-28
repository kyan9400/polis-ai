import http from "k6/http";
import { check, sleep } from "k6";
import { Trend } from "k6/metrics";
const password = JSON.parse(open("/run/secrets/accounts")).operator;
const latency = new Trend("registry_ms", true);
const url = "http://web:8080/api/v1/";
const headers = {"Content-Type":"application/json","X-Polis":"1"};
export const options = {
  noCookiesReset:true,
  summaryTrendStats: ['avg','med','p(95)','p(99)','max'],
  stages:[{duration:"10s",target:2},{duration:"30s",target:5},{duration:"10s",target:0}],
  thresholds:{
    checks:["rate>0.99"],http_req_failed:["rate<0.01"],
    registry_ms:["p(95)<1000","p(99)<2500"],
    iterations:["count>20"]
  }
};
export default function(){
  if (__ITER===0){
    const res=http.post(url+"auth/login",JSON.stringify({login:"operator",password}),{headers});
    check(res,{"Сеанс открыт":r=>r.status===200});
  }
  const claims=http.get(url+"claims",{headers});
  latency.add(claims.timings.duration);
  check(claims,{"Реестр доступен":r=>r.status===200 && Array.isArray(r.json())});
  const events=http.get(url+"notifications?unread=true",{headers});
  check(events,{"Лента доступна":r=>r.status===200 && Array.isArray(r.json("items"))});
  sleep(1);
}
