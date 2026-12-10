"""De echte browserplanners afspelen via de Python-regeling, zonder GPIO."""

import json
import math
import shutil
import subprocess
import unittest

import test_motor_control


@unittest.skipUnless(shutil.which("node"), "Node.js is alleen voor deze browserplannertest nodig")
class PatroonAfspelenTest(unittest.TestCase):
    def test_patronen_en_home_zonder_herhaald_schakelen_bij_lage_snelheid(self):
        opstelling = test_motor_control.MotorRegelingTest()
        opstelling.setUp()
        motor, klok = opstelling.motor, opstelling.klok
        pagina = motor["PAGINA"]
        planners = pagina[pagina.index("function maakHomeRit("):pagina.index("async function startRit(")]
        script = "global.window=globalThis;\n" + motor["SIMULATIE"] + """
const AXES=['A','B','C'],TAU=2*Math.PI,RIT_DT=.02,P=MotioPatterns;
const D=MotioGeometry.DEFAULT_CONFIG,k=1.5;
const config={...D,maxRPM:Math.min(D.maxRPM*k,7.2),maxPaperRPM:Math.min(D.maxPaperRPM*k,9),
 acceleration:Math.min(D.acceleration*k*k,.9*27*TAU/60),
 paperAcceleration:Math.min(D.paperAcceleration*k*k,.9*20*TAU/60),
 maxPenSpeed:D.maxPenSpeed*k,maxPenAcceleration:D.maxPenAcceleration*k*k,
 rpmA:D.rpmA*k,rpmB:D.rpmB*k,rpmC:D.rpmC*k};
let sim;
const fac=a=>sim.geometry[a].motorSign*sim.geometry[a].ratio;
""" + planners + """
const result=[];
for(const id of ['flower5','circle','spiral','vives']){
 const p=P.get(id);
 sim=new MotioSimulation.Simulation({...config,patternId:id,rpmC:-p.rpm*k});
 const patroon=maakPatroonRit();if(patroon.fout)throw Error(patroon.fout);
 result.push({...patroon,id});
 const g=sim.geometry;
 const home=MotioKinematics.inverse(sim.config,{x:g.paper.x,y:g.paper.y},sim.pose,true);
 sim.q={...home.q,C:0};sim.setPose(MotioMechanics.inspect(sim.config,sim.q));sim.powered=true;
 const rit=maakHomeRit(null);if(!rit)throw Error(sim.message);
 result.push({...rit,id:'home_'+id});
}
process.stdout.write(JSON.stringify(result));
"""
        resultaat = subprocess.run([shutil.which("node"), "-"], input=script, text=True,
                                   encoding="utf-8", capture_output=True, check=True, timeout=30)
        for tabel in json.loads(resultaat.stdout):
            with self.subTest(patroon=tabel["id"]):
                klok.nu = 0.0
                machine = motor["Machine"](regelen=False)
                for j, as_ in enumerate(machine.assen.values()):
                    as_.synchroniseer(tabel["tabel"][0][j])
                machine.aan = True
                machine._rit_start({"id": 1, "dt": tabel["dt"], "tabel": tabel["tabel"]})
                grootste_fout = 0.0
                for i in range(1, math.ceil((tabel["duur"] + 2) * 100) + 1):
                    klok.nu = i / 100
                    for naam, (doel, snelheid) in machine._rit_stap(klok.nu).items():
                        as_ = machine.assen[naam]
                        fout = as_.regel(i / 100, doel, snelheid) * as_.spr
                        grootste_fout = max(grootste_fout, abs(fout))
                self.assertLess(grootste_fout, 8, "Meer dan acht microstappen planningsachterstand")
                if tabel["id"] == "spiral":
                    self.assertLessEqual(machine.assen["B"].stappen.starts, 4,
                                         "Langzame spiraalas schakelt steeds opnieuw in")
                if tabel["id"] == "circle":
                    self.assertEqual(machine.assen["C"].stappen.starts, 1)
                    self.assertEqual(machine.assen["A"].stappen.starts, 0)
                    self.assertEqual(machine.assen["B"].stappen.starts, 0)
                for as_ in machine.assen.values():
                    self.assertEqual(as_.freq, 0)


if __name__ == "__main__":
    unittest.main()
