/** Notification only: use an already authorized report URL from the existing Worker. */
export function reportEmail(reportUrl:string, expectedOrigin:string): {html:string;text:string} {
  const url=new URL(reportUrl); const origin=new URL(expectedOrigin);
  if(url.protocol!=='https:'||url.origin!==origin.origin||url.username||url.password) throw new Error('Invalid report URL');
  const safe=url.href.replace(/&/g,'&amp;').replace(/"/g,'&quot;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
  return {html:`<!doctype html><html lang="en"><body style="padding:24px;text-align:center;font-family:Arial,sans-serif"><a href="${safe}" style="display:inline-block;background:#17372C;color:#fff;text-decoration:none;padding:15px 28px;border-radius:9px;font-size:16px;font-weight:bold">View Workout Report</a></body></html>`,text:`View Workout Report: ${url.href}`};
}
