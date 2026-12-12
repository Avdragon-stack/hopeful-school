import {ImageResponse} from "next/og";

export const alt="Hopeful Generation Academy — Grades 9–12 admissions";
export const size={width:1200,height:630};
export const contentType="image/png";

export default function OpenGraphImage(){
  return new ImageResponse(
    <div style={{width:"100%",height:"100%",display:"flex",position:"relative",overflow:"hidden",background:"#102f29",color:"white",padding:"72px 82px",fontFamily:"sans-serif"}}>
      <div style={{position:"absolute",width:420,height:420,borderRadius:999,background:"rgba(216,171,57,.14)",right:-100,top:-130}}/>
      <div style={{position:"absolute",width:350,height:350,borderRadius:999,background:"rgba(45,160,119,.15)",left:-120,bottom:-170}}/>
      <div style={{display:"flex",flexDirection:"column",justifyContent:"space-between"}}>
        <div style={{display:"flex",alignItems:"center",gap:18}}>
          <div style={{display:"flex",alignItems:"center",justifyContent:"center",width:76,height:76,borderRadius:20,background:"#ffffff",color:"#123c32",fontSize:28,fontWeight:800}}>HGA</div>
          <div style={{display:"flex",flexDirection:"column"}}><span style={{fontSize:31,fontWeight:800}}>Hopeful Generation Academy</span><span style={{fontSize:17,color:"rgba(255,255,255,.62)",letterSpacing:3,textTransform:"uppercase"}}>Addis Ababa · Ethiopia</span></div>
        </div>
        <div style={{display:"flex",flexDirection:"column",maxWidth:880}}>
          <span style={{fontSize:21,color:"#e9c86a",fontWeight:700,letterSpacing:2,textTransform:"uppercase"}}>Grades 9–12 Admissions</span>
          <span style={{fontSize:68,lineHeight:1.05,fontWeight:850,letterSpacing:-2,marginTop:18}}>Build knowledge, character and hope.</span>
          <span style={{fontSize:23,lineHeight:1.5,color:"rgba(255,255,255,.68)",marginTop:24}}>Secure online applications for General, Natural Science and Social Science programs.</span>
        </div>
      </div>
    </div>,
    size,
  );
}
