import * as T from 'three';

export function drawLivePose(target,pose,upper,{project,byName,rigGroup,applyGrounding,drawBody,gizmo,ghostGroup,skeletonGroup,bodyGroup,renderer,scene}){
  for(const name of project.channelNames){
    const node=byName[name],rest=node.userData.bone;
    node.position.fromArray(rest.position);
    node.quaternion.fromArray(rest.quaternion);
    if(pose[name])node.quaternion.multiply(new T.Quaternion().fromArray(pose[name]));
  }
  rigGroup.updateMatrixWorld(true);
  applyGrounding(true);
  drawBody();
  const helper=gizmo.getHelper(),visible=helper.visible;
  helper.visible=ghostGroup.visible=skeletonGroup.visible=false;
  bodyGroup.visible=true;
  const cam=new T.OrthographicCamera(-1.35,1.35,1.12,-1.12,.01,20);
  cam.up.set(0,0,1);
  cam.position.set(.36,4,upper?1.42:1.06);
  cam.lookAt(0,0,upper?1.35:.95);
  cam.zoom=upper?1.36:1;
  cam.updateProjectionMatrix();
  renderer.render(scene,cam);
  const context=target.getContext('2d');
  context.clearRect(0,0,target.width,target.height);
  context.drawImage(renderer.domElement,0,0,target.width,target.height);
  helper.visible=visible;
}

