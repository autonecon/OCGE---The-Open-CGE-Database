# China twin test shocks (China trade-gap scope section 6, 12 Dec 2026): the same China-related shocks on a "without"
# build and its China twin, so the effect of the two China fixes on model results can be read side by side.
#
#   julia --project=dataset/build/s15_har/julia dataset/build/tools/china_twin_shocks.jl <S15 output dir> <label> <result.csv>
#
# Steps for one database:
#   1. Read the S15 HAR files (our own build, not licensed GTAP data), aggregate to one China-focused map:
#      13 regions (CHN HKG TWN KOR JPN MYS VNM THA USA EU27 GBR IND rest) and 10 sector groups.
#   2. Calibrate (calibration closure), re-solve unshocked (check: output moves <= 1e-6).
#   3. Run each shock from the unshocked solution, default (standard static GTAP v7) closure:
#        us25      US tariff +25 points on all goods from China (tms power x (1 + t + 0.25) / (1 + t))
#        cn25      China retaliation: +25 points on all goods from the US
#        both25    us25 and cn25 together
#        chip35    chip-control proxy: export tax +35 points on electronics to China from USA EU27 JPN KOR TWN
#                  (txs power, as in the 8 Dec stress test)
#        min25     China minerals export tax: +25 points on its metal ores and non-ferrous metals exports to all
#   4. Results per shock and region: real GDP % (package calculate_gdp: post quantities at base prices), utility %,
#      real imports and exports % (qxs at base CIF / FOB prices), and real exports to China %.
# Every row: label,shock,measure,region,value. Comments explain each block; numbers are % changes unless stated.
using HeaderArrayFile
using NamedArrays
using JuMP
using GlobalTradeAnalysisProjectModelV7
include(joinpath(@__DIR__, "..", "s15_har", "julia", "prepare_for_solve.jl"))   # armington_swap!, fill_zero_weight_parameters!

const OUT, LABEL, RESULT = ARGS[1], ARGS[2], ARGS[3]

# --- Region and sector groups of the test map -------------------------------------------------------------------
const EU27 = Set(split("aut bel bgr hrv cyp cze dnk est fin fra deu grc hun irl ita lva ltu lux mlt nld pol prt rou svk svn esp swe"))
const OWN = Set(split("chn hkg twn kor jpn mys vnm tha usa gbr ind"))
regroup(r) = r in OWN ? r : (r in EU27 ? "eu27" : "rest")
const SECT = Dict(
    "agri" => split("crp for fsh fbt"), "energy" => split("coa oil gas pet ely"), "metals" => split("ore nfm stl"),
    "chem" => split("chm pha rpl"), "elc" => ["elc"], "mach" => split("eeq mac"), "vehic" => split("mvh shp tre"),
    "lightmfg" => split("tal wod pap nmm fmp omf min msp"))
function secgroup(c)
    for (g, cs) in SECT
        c in cs && return g
    end
    return "services"   # everything from water and construction on
end

# --- Load the HAR files (same reading as s16_final/julia/map_suite.jl) ----------------------------------------------
load(path) = (har = HeaderArrayFile.File(path); Dict(string(k) => v for (k, v) in zip(keys(har), values(har))))
setvec(x) = String.(strip.(String.(collect(HeaderArrayFile.data(HeaderArrayFile.data(x))))))
raw = Dict(f => load(joinpath(OUT, "gsdf$(f).har")) for f in ("set", "par", "dat"))
sets = Dict(k => setvec(raw["set"][k]) for k in ("reg", "comm", "acts", "endw", "marg"))
hData0 = Dict(k => NamedArray(v) for (k, v) in raw["dat"] if k != "drel")
hPar0 = Dict(k => NamedArray(v) for (k, v) in raw["par"] if k != "drel")
hSets0 = Dict("reg" => sets["reg"], "comm" => sets["comm"], "acts" => sets["acts"], "marg" => sets["marg"], "endw" => sets["endw"])

regMap = NamedArray([regroup(lowercase(r)) for r in sets["reg"]], sets["reg"])
comMap = NamedArray([secgroup(lowercase(c)) for c in sets["comm"]], sets["comm"])
endMap = NamedArray(copy(sets["endw"]), sets["endw"])   # factors kept as they are
agg = aggregate_data(; hData = deepcopy(hData0), hParameters = deepcopy(hPar0), hSets = hSets0, comMap, regMap, endMap)
fill_zero_weight_parameters!(agg.hParameters, hPar0, [comMap, regMap, endMap])
armington_swap!(agg.hData)

# --- Calibrate, then the unshocked solve ---------------------------------------------------------------------------
mc = generate_initial_model(; hSets = agg.hSets, hData = agg.hData, hParameters = agg.hParameters)
set_attribute(mc.model, "print_level", 0)
(; fixed_calibration, data_calibration) = generate_calibration_inputs(mc, deepcopy(mc.data))
fixed_default = deepcopy(mc.fixed)
mc.data, mc.fixed = data_calibration, fixed_calibration
run_model!(mc; max_iter = 3000)
is_solved_and_feasible(mc.model) || error("calibration failed")
calibrated = deepcopy(mc.data)
rebuild_model!(mc); set_attribute(mc.model, "print_level", 0)
mc.fixed, mc.data = deepcopy(fixed_default), deepcopy(calibrated)
run_model!(mc)
is_solved_and_feasible(mc.model) || error("unshocked solve failed")
base = deepcopy(mc.data)
mv = maximum(abs.(Array(base["qo"]) ./ Array(calibrated["qo"]) .- 1))
mv <= 1e-6 || error("unshocked solve moved output by $mv")
reg, comm = agg.hSets["reg"], agg.hSets["comm"]
goods = [c for c in comm if c != "services"]

out = ["label,shock,measure,region,value", "$LABEL,none,base_resolve_max_change,all,$mv"]
z(x) = isnan(x) ? 0.0 : x
# base GDP (USD million) by region, for reading the shares
gdp0 = calculate_gdp(; sets = agg.hSets, data0 = base, data1 = base)
for r in reg
    push!(out, "$LABEL,none,base_gdp_usd_m,$r,$(gdp0[r])")
    push!(out, "$LABEL,none,base_imports_usd_m,$r,$(sum(z(base["qxs"][c, s, r] * base["pcif"][c, s, r]) for c in comm, s in reg))")
end

# --- Shocks ------------------------------------------------------------------------------------------------------
# addpts!(key, c, s, d, pts): raise a power-of-tax by pts points: power x (power + pts) / power.
addpts!(d, key, c, s, r, pts) = (d[key][c, s, r] = d[key][c, s, r] + pts)
function shock!(d, name)
    if name in ("us25", "both25")
        for c in goods; addpts!(d, "tms", c, "chn", "usa", 0.25); end
    end
    if name in ("cn25", "both25")
        for c in goods; addpts!(d, "tms", c, "usa", "chn", 0.25); end
    end
    if name == "chip35"
        for s in ("usa", "eu27", "jpn", "kor", "twn"); addpts!(d, "txs", "elc", s, "chn", 0.35); end
    end
    if name == "min25"
        for r in reg
            r == "chn" && continue
            addpts!(d, "txs", "metals", "chn", r, 0.25)
        end
    end
end

for name in ("us25", "cn25", "both25", "chip35", "min25")
    mc.fixed, mc.data = deepcopy(fixed_default), deepcopy(base)
    shock!(mc.data, name)
    run_model!(mc)
    st = termination_status(mc.model)
    push!(out, "$LABEL,$name,status,all,$(is_solved_and_feasible(mc.model) ? 1 : 0)")
    is_solved_and_feasible(mc.model) || (println("$name: $st"); continue)
    d1 = mc.data
    gdp1 = calculate_gdp(; sets = agg.hSets, data0 = base, data1 = d1)
    for r in reg
        push!(out, "$LABEL,$name,real_gdp_pct,$r,$(100 * (gdp1[r] / gdp0[r] - 1))")
        push!(out, "$LABEL,$name,utility_pct,$r,$(100 * (d1["u"][r] / base["u"][r] - 1))")
        m0 = sum(z(base["qxs"][c, s, r] * base["pcif"][c, s, r]) for c in comm, s in reg)
        m1 = sum(z(d1["qxs"][c, s, r] * base["pcif"][c, s, r]) for c in comm, s in reg)
        x0 = sum(z(base["qxs"][c, r, t] * base["pfob"][c, r, t]) for c in comm, t in reg)
        x1 = sum(z(d1["qxs"][c, r, t] * base["pfob"][c, r, t]) for c in comm, t in reg)
        push!(out, "$LABEL,$name,real_imports_pct,$r,$(100 * (m1 / m0 - 1))")
        push!(out, "$LABEL,$name,real_exports_pct,$r,$(100 * (x1 / x0 - 1))")
        if r != "chn"
            c0 = sum(z(base["qxs"][c, r, "chn"] * base["pfob"][c, r, "chn"]) for c in comm)
            c1 = sum(z(d1["qxs"][c, r, "chn"] * base["pfob"][c, r, "chn"]) for c in comm)
            c0 > 0 && push!(out, "$LABEL,$name,real_exports_to_chn_pct,$r,$(100 * (c1 / c0 - 1))")
        end
    end
    println("$name done")
end
open(RESULT, "w") do io
    foreach(l -> println(io, l), out)
end
