# Model-run preparation of an aggregated data base for GlobalTradeAnalysisProjectModelV7 (levels form).
#
# The Julia port writes each Armington nest as log(q_dom), log(q_imp) .== log(ces(...)) for every agent with
# purchases of the composite, so an agent that buys a commodity only from domestic producers or only from
# imports gives log(0) and Ipopt stops on an invalid number. GEMPACK's linear form has no such problem, and
# the GTAP data base has no such cells (every firm cell is either zero or positive on both sides). This data base keeps the structural zeros of the source tables (S13 FIT), so an
# aggregation can have such cells.
#
# armington_swap! gives each such agent a small amount of the missing side by swapping it with the agent
# of the same commodity and region that buys most of the missing side: agent i gives eps of its only side and takes eps of the
# other; donor k does the opposite. Region totals of domestic and imported purchases at basic prices are
# unchanged (market clearing holds), and so is each agent's total at basic and at purchasers' prices. Each agent
# moves both sides at its own power on that side, so tax revenue is unchanged too (measured at 1.5e-11 on the
# smoke map, S15 QA N1); the donor's average powers shift by at most a few 1e-7. eps is SHARE times the agent's purchases, at most half of what the donor holds.
# The data base itself is not changed: this runs on the aggregated copy in memory (choice model_run_prep).
# Called from model_check.jl (S15) and s16_final/julia/map_suite.jl (S16) on each aggregated data base,
# before calibration. hData is the package's Dict of lower-case header name => NamedArray (values in USD million).
# Functions: armington_swap! (one-sided Armington agents), fill_zero_weight_parameters! (NaN parameter cells
# after aggregation) and share_floor! (lower bound of the CES share parameters in the solver).
using NamedArrays

const SHARE = 1e-6  # eps as a share of the agent's purchases (our choice of value)

# Returns (number of swaps, total value moved). Agents: every activity (firms, VDF/VMF), then households (VDP/VMP),
# government (VDG/VMG) and investment (VDI/VMI). Each entry is (domestic header stem, import header stem,
# activity name or nothing for final demand); "b" or "p" is appended for basic or purchasers' prices.
function armington_swap!(hData)
    agents = Tuple{String,String,Union{Nothing,String}}[]
    acts = names(hData["vdfb"], 2)
    for a in acts
        push!(agents, ("vdf", "vmf", a))
    end
    push!(agents, ("vdp", "vmp", nothing), ("vdg", "vmg", nothing), ("vdi", "vmi", nothing))
    comm = names(hData["vdfb"], 1)
    reg = names(hData["vdfb"], 3)
    get(k, a, c, r) = a === nothing ? hData[k][c, r] : hData[k][c, a, r]  # read a cell; final-demand headers have no activity dimension
    # Add v to a cell, with or without the activity dimension.
    function add!(k, a, c, r, v)
        if a === nothing
            hData[k][c, r] += v
        else
            hData[k][c, a, r] += v
        end
    end
    n = 0
    moved = 0.0
    for r in reg, c in comm
        for (d, m, a) in agents
            db, mb = get(d * "b", a, c, r), get(m * "b", a, c, r)
            (db > 0) == (mb > 0) && continue  # skip agents that buy both sides or neither
            only, other = db > 0 ? (d, m) : (m, d)  # only = the side the agent buys; other = the side it lacks
            total = db + mb
            power = get(only * "p", a, c, r) / get(only * "b", a, c, r)  # the agent's tax power (purchaser / basic) on the side it buys
            # donor: the agent with the most of the missing side
            best, bestv = nothing, 0.0
            for (d2, m2, a2) in agents
                (d2, a2) == (d, a) && continue
                v = get((other == d ? d2 : m2) * "b", a2, c, r)  # the candidate donor's holding of the missing side
                if v > bestv
                    best, bestv = (d2, m2, a2), v
                end
            end
            # A region with no purchases of the missing side at all (332 commodity-region pairs in the full data base,
            # e.g. coa in ARE: no domestic output) has no donor; a map that keeps such a pair needs it pooled.
            best === nothing && error("no donor for $c in $r: the region has no $(other == d ? "domestic" : "imported") purchases of $c by any agent; pool $c or $r on this map")
            (d2, m2, a2) = best
            o2, s2 = other == d ? (d2, m2) : (m2, d2)  # o2 = donor's side that is missing for agent i; s2 = the donor's other side
            eps = min(SHARE * total, 0.5 * bestv)  # small, and never more than half of the donor's holding
            p2 = get(o2 * "p", a2, c, r) / get(o2 * "b", a2, c, r)  # the donor's tax power on that side
            # Agent i: eps less of its only side, eps more of the other, both at its own power p.
            # Donor: eps less of side o2, eps more of side s2, both at its power p2. Totals by side and by
            # agent are unchanged at basic prices; each agent's purchaser total is unchanged too.
            add!(only * "b", a, c, r, -eps); add!(only * "p", a, c, r, -eps * power)
            add!(other * "b", a, c, r, eps); add!(other * "p", a, c, r, eps * power)
            add!(o2 * "b", a2, c, r, -eps); add!(o2 * "p", a2, c, r, -eps * p2)
            add!(s2 * "b", a2, c, r, eps); add!(s2 * "p", a2, c, r, eps * p2)
            n += 1
            moved += eps
        end
    end
    return n, moved
end

# Zero-weight parameter cells (beta v4, S16 2026-10-26). aggregate_data averages each parameter over the members of a
# (commodity group, region group) cell weighted by the cell's flows. A cell whose weights sum to 0 comes out 0/0 = NaN:
# BFA and KEN (and the other no-refinery regions) have no crude flows at all, so with crude as its own sector and the
# region alone in its group SUBP, INCP, ESBV, ESBM, ESBD, ESBQ, ESBT, ESBC and ETRQ are NaN for (oil, region) and the
# package stops on fix(NaN). fill_zero_weight_parameters! sets each such cell to the unweighted mean of the members'
# values (for a single-member group, the member's own value). The cell carries no flows, so the model is unchanged;
# every other cell is left bit-identical. Users of their own aggregation tools need the same fallback (README).
const ZERO_WEIGHT_SOURCE = Dict("esbc" => "esbt")      # the package aggregates esbc from the esbt values

# The aggregation map (a NamedArray: member element => group) whose members are exactly elems, if any.
function _dim_map(maps, elems)
    for m in maps
        Set(names(m, 1)) == Set(elems) && return m
    end
    return nothing                                       # a set the map leaves as it is (marg)
end

# Fills NaN cells of the aggregated parameters (hParAgg) from the disaggregated ones (hPar). maps are the
# aggregation maps (commodities, regions, endowments). Returns the filled cells as (header, group labels, value).
function fill_zero_weight_parameters!(hParAgg, hPar, maps)
    filled = Tuple{String,Vector{String},Float64}[]
    for k in sort(collect(keys(hParAgg)))
        v = hParAgg[k]
        (v isa NamedArray && eltype(v) <: AbstractFloat && any(isnan, v)) || continue  # only float NamedArrays that have at least one NaN cell
        src = hPar[get(ZERO_WEIGHT_SOURCE, k, k)]
        ndims(src) == ndims(v) || continue  # skip if the dimensions do not line up (nothing to average)
        dmaps = [_dim_map(maps, names(src, d)) for d in 1:ndims(src)]
        # For each NaN cell: its group label on each dimension, the members of that group in the source data,
        # and the unweighted mean of the finite member values.
        for I in findall(isnan, Array(v))
            g = [names(v, d)[I[d]] for d in 1:ndims(v)]
            members = [dmaps[d] === nothing ? findall(==(g[d]), names(src, d)) :
                       findall(==(g[d]), Array(dmaps[d])) for d in 1:ndims(v)]
            vals = [Float64(src[J...]) for J in Iterators.product(members...)]
            vals = filter(isfinite, vals)
            isempty(vals) && continue
            x = sum(vals) / length(vals)
            v[I] = x
            push!(filled, (k, g, x))
        end
    end
    return filled
end

# v6.1 share floor (a solve setting; the data base is not changed). The package bounds every share parameter α_* at
# 1e-8 (generate_starting_values.jl, α_min). In a CES nest with elasticity σ the data-implied share parameter of input
# i is p_i q_i^(1/σ) over its sum (helpers/prepare_initial_calibrated_parameters.jl, ces_parameters), so at the GTAP
# ESUBVA of 0.2 in coa, oil, gas, ore, min and msp it is the factor payment to the fifth power: a labour type paid less
# than (1e-8)^(1/5), about 2.5%, of the activity's largest factor payment has a data-implied share below the bound. The
# bound then cuts off the data point and calibration ends somewhere else (v6, one-region maps: UZB stops at 581
# iterations and NGA at 3,000, each with core variables moving by more than 1e10 on the unshocked re-solve).
# share_floor! sets one stated floor, SHARE_FLOOR, on every α_* share parameter except α_qinv (the net-investment share,
# which is not a CES share). It is below any share the data imply, so it changes nothing where the package bound does
# not bind (our choice of value; GTAP's GEMPACK form has no such bound). Returns the number of parameter blocks changed.
const SHARE_FLOOR = 1e-30

# mc is the model container; mc.lower holds the lower bound of each parameter block by name.
function share_floor!(mc; floor::Float64 = SHARE_FLOOR)
    n = 0
    for k in collect(keys(mc.lower))
        (startswith(k, "α_") && k != "α_qinv") || continue
        mc.lower[k] = floor
        n += 1
    end
    return n
end
